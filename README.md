# Agentopolis

Agentopolis is an open-source, server-hosted agent-based civilization
simulator. It combines a deterministic Python simulation kernel with a live
graphical town view and optional OpenAI-compatible model escalation.

## Current status

This repository is an active early-stage prototype. The working vertical slice
includes seeded agents, needs, professions, economy metrics, relationships,
population growth and mortality, role-based movement, civic/technology
locations, FastAPI state APIs, a PixiJS/React world view, and a FreeLLMAPI
adapter. Experiment execution, rich asset rendering, and many institutions are
still under development.

## Quickstart

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
python -m sim.run --config config/default.yaml --output run.json
pytest
```

Start the service:

```bash
AGENTOPOLIS_CONTROL_TOKEN=change-me python -m backend
```

The service exposes `/health`, `/api/state`, `/api/agents`, `/api/metrics`,
`/api/events`, `/api/export.json`, and `/ws`.

## Help wanted

Contributors are especially welcome for:

- isometric/pixel-art buildings and accessible world rendering;
- household, family, fertility, migration, disease, and housing models;
- experiment matrix execution and statistical comparison views;
- provider adapters, prompt schemas, and replay-safe escalation tests;
- Redis workers, Docker Compose, checkpoints, and CI;
- property-based economy tests and evaluation notebooks;
- documentation, UX research, and reproducible benchmark scenarios.

Please open an issue before large architectural changes. See
`CONTRIBUTING.md`, `SECURITY.md`, and `ROADMAP.md`.

## Privacy and cost

No telemetry is enabled by default. The simulation works without an LLM or paid
service. Provider keys belong in an untracked `.env` file and should never be
sent to the browser or committed.

