from __future__ import annotations

import json
import asyncio
import os
from pathlib import Path
import sqlite3
from typing import Any

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import yaml

from sim.engine import Simulation, SimulationConfig
from sim.llm import OpenAICompatProvider


DB_PATH = Path(os.getenv("AGENTOPOLIS_DB", "agentopolis.db"))
CONFIG_PATH = Path(os.getenv("AGENTOPOLIS_CONFIG", "config/default.yaml"))
CONTROL_TOKEN = os.getenv("AGENTOPOLIS_CONTROL_TOKEN", "")


class PolicyChange(BaseModel):
    wage_floor: int | None = Field(default=None, ge=0)
    tax_rate: float | None = Field(default=None, ge=0, le=1)
    education_budget: float | None = Field(default=None, ge=0, le=1)


def _config() -> SimulationConfig:
    return SimulationConfig.from_mapping(yaml.safe_load(CONFIG_PATH.read_text()))


def _db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, tick INTEGER NOT NULL, payload TEXT NOT NULL)")
    return connection


app = FastAPI(title="Agentopolis", version="0.1.0")
simulation = Simulation(_config())
llm_provider = OpenAICompatProvider()
tick_task: asyncio.Task[None] | None = None


def _load_latest() -> None:
    """Resume the most recent checkpoint, if one exists."""
    if not DB_PATH.exists():
        return
    with _db() as connection:
        row = connection.execute("SELECT payload FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        simulation.restore(json.loads(row[0]))


_load_latest()


@app.on_event("startup")
async def start_clock() -> None:
    global tick_task
    tick_task = asyncio.create_task(_clock())


@app.on_event("shutdown")
async def stop_clock() -> None:
    if tick_task:
        tick_task.cancel()
    _save_run()


async def _clock() -> None:
    while True:
        await asyncio.sleep(simulation.config.tick_seconds)
        simulation.step(allow_beyond_limit=True)
        _save_run()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "tick": simulation.tick, "population": len(simulation.agents), "llm": "configured" if os.getenv("LLM_ENABLED", "false").lower() == "true" else "disabled"}


@app.get("/api/llm/status")
def llm_status() -> dict[str, Any]:
    return {"enabled": os.getenv("LLM_ENABLED", "false").lower() == "true", "provider": "openai_compat", "base_url": llm_provider.base_url, "model": llm_provider.model, "endpoint": f"{llm_provider.base_url}/chat/completions"}


@app.get("/api/state")
def state() -> dict[str, Any]:
    return simulation.snapshot()


@app.get("/api/agents")
def agents() -> list[dict[str, Any]]:
    return simulation.snapshot()["agents"]


@app.get("/api/agents/{agent_id}")
def agent(agent_id: int) -> dict[str, Any]:
    for item in simulation.snapshot()["agents"]:
        if item["id"] == agent_id:
            item["relationships"] = {
                str(other): trust for (source, other), trust in simulation.relationships.items() if source == agent_id
            }
            return item
    raise HTTPException(status_code=404, detail="agent not found")


@app.get("/api/events")
def events(after_tick: int = 0) -> list[dict[str, Any]]:
    return [event for event in simulation.events if event["tick"] >= after_tick]


@app.get("/api/metrics")
def metrics(from_tick: int = 0, to_tick: int | None = None) -> list[dict[str, Any]]:
    return [metric for metric in simulation.metrics if metric["tick"] >= from_tick and (to_tick is None or metric["tick"] <= to_tick)]


@app.get("/api/runs")
def runs(limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 100))
    with _db() as connection:
        rows = connection.execute("SELECT id, tick FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"id": row[0], "tick": row[1]} for row in rows]


@app.get("/api/export.json")
def export_json() -> Response:
    return Response(content=json.dumps({"manifest": {"seed": simulation.config.seed, "config_version": simulation.config.version}, **simulation.snapshot(), "events": simulation.events}, sort_keys=True), media_type="application/json", headers={"Content-Disposition": "attachment; filename=agentopolis-run.json"})


@app.get("/api/experiments")
def experiments() -> list[dict[str, Any]]:
    directory = Path(os.getenv("AGENTOPOLIS_EXPERIMENTS", "experiments"))
    if not directory.exists():
        return []
    return [{"name": path.stem, "file": str(path), "format": "yaml"} for path in sorted(directory.glob("*.yaml"))]


@app.post("/api/tick")
def tick(x_control_token: str | None = Header(default=None)) -> dict[str, Any]:
    _require_control(x_control_token)
    simulation.step()
    _save_run()
    return simulation.snapshot()


@app.post("/api/policy")
def policy(change: PolicyChange, x_control_token: str | None = Header(default=None)) -> dict[str, Any]:
    _require_control(x_control_token)
    simulation.set_policy(**change.model_dump(exclude_none=True))
    return {"institution": simulation.snapshot()["institution"]}


@app.websocket("/ws")
async def websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        await websocket.send_json(simulation.snapshot())
        while True:
            message = await websocket.receive_json()
            if message.get("action") == "state":
                await websocket.send_json(simulation.snapshot())
            else:
                await websocket.send_json({"error": "read-only websocket; use REST control endpoints"})
    except WebSocketDisconnect:
        return


def _require_control(token: str | None) -> None:
    if not CONTROL_TOKEN or token != CONTROL_TOKEN:
        raise HTTPException(status_code=403, detail="control token required")


def _save_run() -> None:
    payload = json.dumps(simulation.snapshot(), sort_keys=True)
    with _db() as connection:
        connection.execute("INSERT INTO runs(tick, payload) VALUES (?, ?)", (simulation.tick, payload))


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")

