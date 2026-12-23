import pytest

from sim.engine import Simulation, SimulationConfig


def test_policy_changes_are_auditable() -> None:
    sim = Simulation(SimulationConfig(1, 3, 10, 20, 1.0, 0.02, 24, 6, 18))
    sim.set_policy(wage_floor=8, tax_rate=0.2)
    assert sim.institution.wage_floor == 8
    assert any(event["kind"] == "policy_changed" for event in sim.events)


def test_treasury_is_funded_by_taxed_wages() -> None:
    sim = Simulation(SimulationConfig(1, 3, 10, 30, 1.0, 0.02, 24, 6, 18))
    sim.run(24)
    assert sim.institution.treasury >= 0
    assert sum(metric["treasury"] for metric in sim.metrics) > 0
    assert sim.metrics[-1]["treasury"] == pytest.approx(sim.institution.treasury, abs=0.01)


def test_social_relationships_are_bounded() -> None:
    sim = Simulation(SimulationConfig(1, 4, 10, 50, 1.0, 0.02, 24, 6, 18))
    sim.run()
    assert all(0 <= value <= 1 for value in sim.relationships.values())
