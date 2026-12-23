from __future__ import annotations

import argparse
import json
from pathlib import Path
try:
    import yaml
except ModuleNotFoundError:  # keeps the standalone demo runnable before install
    yaml = None

from .engine import Simulation, SimulationConfig


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a deterministic Agentopolis simulation")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    raw = yaml.safe_load(args.config.read_text()) if yaml else _minimal_config(args.config.read_text())
    config = SimulationConfig.from_mapping(raw)
    sim = Simulation(config)
    sim.run()
    payload = {**sim.snapshot(), "events": sim.events}
    text = json.dumps(payload, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(text + "\n")
    else:
        print(text)


def _minimal_config(text: str) -> dict[str, object]:
    """Parse the intentionally small default config without third-party packages."""
    result: dict[str, object] = {"calendar": {}}
    section: dict[str, object] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.endswith(":"):
            section = {}
            result[stripped[:-1]] = section
            continue
        key, value = (part.strip() for part in stripped.split(":", 1))
        if value.lower() in {"true", "false"}:
            parsed: object = value.lower() == "true"
        else:
            try:
                parsed = float(value) if "." in value else int(value)
            except ValueError:
                parsed = value
        (section if section is not None and line.startswith("  ") else result)[key] = parsed
    return result


if __name__ == "__main__":
    main()

