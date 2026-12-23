import copy

import pytest

from sim.engine import Simulation, SimulationConfig
from sim.llm import OpenAICompatProvider


def config(seed: int = 7) -> SimulationConfig:
    return SimulationConfig(1, seed, 10, 200, 1.0, 0.02, 24, 6, 18)


def test_same_seed_replays_identically() -> None:
    a = Simulation(config())
    b = Simulation(config())
    a.run()
    b.run()
    assert a.snapshot() == b.snapshot()
    assert a.events == b.events


def test_different_seed_changes_initial_world() -> None:
    assert Simulation(config(7)).snapshot() != Simulation(config(8)).snapshot()


def test_money_is_conserved_except_explicit_consumption() -> None:
    sim = Simulation(config())
    initial = sum(a.money for a in sim.agents)
    sim.run(24)
    final = sum(a.money for a in sim.agents)
    wages = sum(3 if a.profession != "merchant" else 4 for a in sim.agents) * 12
    assert final <= initial + wages
    assert final >= initial - 2 * len(sim.agents) * 24


def test_config_requires_version_and_positive_population() -> None:
    with pytest.raises(ValueError):
        SimulationConfig.from_mapping({"version": 2, "start_population": 1})
    with pytest.raises(ValueError):
        SimulationConfig.from_mapping({"version": 1, "start_population": 0})


def test_daily_demographics_add_newborns() -> None:
    sim = Simulation(config())
    sim.run(24)
    assert len(sim.agents) == 11
    assert any(agent.age == 0 for agent in sim.agents)
    assert any(event["kind"] == "births" for event in sim.events)


def test_openai_compat_provider_has_expected_endpoint() -> None:
    provider = OpenAICompatProvider(base_url="http://gateway/v1")
    assert provider.base_url == "http://gateway/v1"

