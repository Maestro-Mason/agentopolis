from sim.engine import Simulation, SimulationConfig


def test_simulation_snapshot_restores_progress() -> None:
    config = SimulationConfig(1, 7, 10, 30, 1.0, 0.02, 24, 6, 18)
    original = Simulation(config)
    original.run(5)

    restored = Simulation(config)
    restored.restore(original.snapshot())

    assert restored.tick == 5
    assert len(restored.agents) == len(original.agents)
    assert restored.institution.treasury == original.institution.treasury
    assert restored.metrics == original.metrics
