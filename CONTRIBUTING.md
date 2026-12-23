# Contributing to Agentopolis

Thank you for helping build an open, inspectable civilization simulator.

## Development

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
python -m sim.run --config config/default.yaml --output run.json
```

Frontend development runs from `frontend/` with `npm install` and `npm run dev`.

Please keep the simulation package independent of web, Redis, and provider code.
Add deterministic tests for behavior changes, document assumptions, and never
commit `.env`, API keys, databases, or generated bundles.

