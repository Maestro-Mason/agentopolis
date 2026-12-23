from __future__ import annotations

from dataclasses import asdict, dataclass, field
import random
from typing import Any


@dataclass(frozen=True)
class SimulationConfig:
    version: int
    seed: int
    start_population: int
    ticks: int
    tick_seconds: float
    daily_growth_rate: float
    ticks_per_day: int
    daylight_start: int
    daylight_end: int

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> "SimulationConfig":
        if raw.get("version") != 1:
            raise ValueError("config.version must be 1")
        calendar = raw.get("calendar", {})
        population = int(raw.get("start_population", 10))
        if population < 1:
            raise ValueError("start_population must be positive")
        return cls(
            version=1,
            seed=int(raw.get("seed", 1)),
            start_population=population,
            ticks=int(raw.get("ticks", 200)),
            tick_seconds=float(raw.get("tick_seconds", 1.0)),
            daily_growth_rate=float(raw.get("daily_growth_rate", 0.02)),
            ticks_per_day=int(calendar.get("ticks_per_day", 24)),
            daylight_start=int(calendar.get("daylight_start", 6)),
            daylight_end=int(calendar.get("daylight_end", 18)),
        )


@dataclass
class Agent:
    id: int
    name: str
    age: int
    x: int
    y: int
    money: int = 50
    hunger: float = 0.2
    energy: float = 0.8
    social: float = 0.5
    mood: float = 0.5
    profession: str = "laborer"
    inventory: int = 0
    last_action: str = "idle"
    skill: int = 1
    employed: bool = True
    reputation: float = 0.5
    age_days: int = 0


@dataclass
class Business:
    id: int
    name: str
    profession: str
    inventory: int = 20
    cash: int = 100
    employees: list[int] = field(default_factory=list)


@dataclass
class Institution:
    treasury: float = 0.0
    tax_rate: float = 0.10
    education_budget: float = 0.10
    wage_floor: int = 0


@dataclass
class Simulation:
    config: SimulationConfig
    rng: random.Random = field(init=False)
    agents: list[Agent] = field(init=False)
    tick: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    businesses: list[Business] = field(init=False)
    institution: Institution = field(init=False)
    relationships: dict[tuple[int, int], float] = field(init=False)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.config.seed)
        professions = ("farmer", "baker", "merchant", "teacher", "laborer")
        self.agents = [
            Agent(
                id=i,
                name=f"Agent-{i:03d}",
                age=18 + (i * 7 % 53),
                x=self.rng.randrange(20),
                y=self.rng.randrange(20),
                profession=professions[i % len(professions)],
                age_days=(18 + (i * 7 % 53)) * 365,
            )
            for i in range(self.config.start_population)
        ]
        self.businesses = [Business(0, "Town Bakery", "baker"), Business(1, "Town Market", "merchant")]
        self.institution = Institution()
        self.relationships = {(a.id, b.id): 0.5 for a in self.agents for b in self.agents if a.id < b.id}
        for agent in self.agents:
            if agent.profession in ("baker", "merchant"):
                self.businesses[0 if agent.profession == "baker" else 1].employees.append(agent.id)
        self._event("simulation_started", population=len(self.agents))

    @property
    def day(self) -> int:
        return self.tick // self.config.ticks_per_day

    @property
    def hour(self) -> int:
        return self.tick % self.config.ticks_per_day

    def is_daylight(self) -> bool:
        return self.config.daylight_start <= self.hour < self.config.daylight_end

    def step(self, allow_beyond_limit: bool = False) -> None:
        if not allow_beyond_limit and self.tick >= self.config.ticks:
            return
        for agent in self.agents:
            self._act(agent)
        self._collect_taxes_and_apply_policy()
        self._social_update()
        self.tick += 1
        if self.tick > 0 and self.tick % self.config.ticks_per_day == 0:
            self._grow_population()
        self.metrics.append(self._metric_snapshot())

    def run(self, ticks: int | None = None) -> None:
        target = self.tick + (self.config.ticks if ticks is None else ticks)
        while self.tick < target:
            self.step()
        self._event("simulation_completed", tick=self.tick)

    def snapshot(self) -> dict[str, Any]:
        return {
            "config": asdict(self.config),
            "tick": self.tick,
            "agents": [asdict(a) for a in self.agents],
            "businesses": [asdict(b) for b in self.businesses],
            "institution": asdict(self.institution),
            "relationships": {f"{a}:{b}": value for (a, b), value in list(self.relationships.items())},
            "metrics": self.metrics,
            "events": self.events,
        }

    def restore(self, payload: dict[str, Any]) -> None:
        """Restore durable world state while keeping the current config."""
        self.tick = int(payload.get("tick", 0))
        self.agents = [Agent(**item) for item in payload.get("agents", [])]
        self.businesses = [Business(**item) for item in payload.get("businesses", [])]
        self.institution = Institution(**payload.get("institution", {}))
        self.relationships = {}
        for key, value in payload.get("relationships", {}).items():
            source, target = (int(part) for part in key.split(":", 1))
            self.relationships[(source, target)] = float(value)
        self.metrics = list(payload.get("metrics", []))
        self.events = list(payload.get("events", []))
        self.rng = random.Random(self.config.seed + self.tick)

    def _act(self, agent: Agent) -> None:
        self._move_agent(agent)
        if agent.age < 16:
            agent.energy = min(1.0, agent.energy + 0.01)
            agent.last_action = "learn"
            return
        agent.hunger = min(1.0, agent.hunger + 0.025)
        agent.energy = max(0.0, agent.energy - 0.02 if self.is_daylight() else 0.005)
        agent.social = max(0.0, agent.social - 0.01)
        if agent.hunger > 0.78 and agent.money >= 2:
            agent.money -= 2
            agent.hunger = max(0.0, agent.hunger - 0.5)
            agent.last_action = "eat"
        elif agent.energy < 0.25:
            agent.energy = min(1.0, agent.energy + 0.35)
            agent.last_action = "sleep"
        elif self.is_daylight():
            wage = 3 if agent.profession != "merchant" else 4
            wage = max(wage, self.institution.wage_floor)
            agent.money += wage
            tax = wage * self.institution.tax_rate
            self.institution.treasury += tax
            agent.money -= int(tax)
            agent.inventory += 1 if agent.profession in ("farmer", "baker") else 0
            agent.energy = max(0.0, agent.energy - 0.03)
            agent.last_action = "work"
        else:
            agent.social = min(1.0, agent.social + 0.12)
            agent.mood = min(1.0, agent.mood + 0.01)
            agent.last_action = "socialize"

    def _move_agent(self, agent: Agent) -> None:
        if agent.age < 16:
            target = (13, 2) if self.is_daylight() else self._home_for(agent)
        elif self.is_daylight():
            target = {"farmer": (3, 16), "baker": (4, 9), "merchant": (9, 8), "teacher": (13, 2), "laborer": (17, 8)}.get(agent.profession, (6, 2))
        else:
            target = self._home_for(agent)
        if not self.is_daylight() and self.hour >= 20:
            agent.last_action = "commute"
        if agent.x < target[0]:
            agent.x += 1
        elif agent.x > target[0]:
            agent.x -= 1
        elif agent.y < target[1]:
            agent.y += 1
        elif agent.y > target[1]:
            agent.y -= 1

    def _home_for(self, agent: Agent) -> tuple[int, int]:
        return (7 + (agent.id % 6) * 3, 12 + ((agent.id // 6) % 2) * 3)

    def _metric_snapshot(self) -> dict[str, Any]:
        wealth = sorted(a.money for a in self.agents)
        total = sum(wealth)
        gini = 0.0 if not total else sum((2 * i - len(wealth) - 1) * value for i, value in enumerate(wealth)) / (len(wealth) * total)
        employed = sum(a.employed for a in self.agents)
        return {"tick": self.tick, "wealth_gini": round(gini, 6), "employment_rate": employed / len(self.agents), "population": len(self.agents), "total_money": total, "treasury": round(self.institution.treasury, 2), "mean_trust": round(sum(self.relationships.values()) / max(1, len(self.relationships)), 6)}

    def set_policy(self, *, wage_floor: int | None = None, tax_rate: float | None = None, education_budget: float | None = None) -> None:
        if wage_floor is not None and wage_floor < 0:
            raise ValueError("wage_floor cannot be negative")
        if tax_rate is not None and not 0 <= tax_rate <= 1:
            raise ValueError("tax_rate must be between 0 and 1")
        if education_budget is not None and not 0 <= education_budget <= 1:
            raise ValueError("education_budget must be between 0 and 1")
        if wage_floor is not None:
            self.institution.wage_floor = wage_floor
        if tax_rate is not None:
            self.institution.tax_rate = tax_rate
        if education_budget is not None:
            self.institution.education_budget = education_budget
        self._event("policy_changed", wage_floor=self.institution.wage_floor, tax_rate=self.institution.tax_rate, education_budget=self.institution.education_budget)

    def _collect_taxes_and_apply_policy(self) -> None:
        if self.institution.treasury >= len(self.agents) and self.institution.education_budget:
            spend = int(self.institution.treasury * self.institution.education_budget)
            self.institution.treasury -= spend
            for agent in self.agents:
                agent.skill = min(10, agent.skill + (1 if self.rng.random() < 0.01 else 0))

    def _social_update(self) -> None:
        for pair, trust in self.relationships.items():
            a, b = pair
            if self.agents[a].last_action == self.agents[b].last_action == "socialize":
                self.relationships[pair] = min(1.0, trust + 0.02)
            else:
                self.relationships[pair] = max(0.0, trust - 0.001)
        if self.relationships and min(self.relationships.values()) < 0.2:
            self._event("reputation_collapse", minimum_trust=min(self.relationships.values()))

    def _grow_population(self) -> None:
        deaths = []
        for agent in self.agents:
            agent.age_days += 1
            agent.age = agent.age_days // 365
            mortality = 0.00002 if agent.age < 50 else (0.0002 * (1.12 ** (agent.age - 50)))
            if agent.age >= 100 or self.rng.random() < mortality:
                deaths.append(agent.id)
        if deaths:
            dead = set(deaths)
            self.agents = [agent for agent in self.agents if agent.id not in dead]
            self.relationships = {pair: trust for pair, trust in self.relationships.items() if pair[0] not in dead and pair[1] not in dead}
            self._event("deaths", count=len(deaths), population=len(self.agents))
        births = max(1, int(len(self.agents) * self.config.daily_growth_rate))
        professions = ("farmer", "baker", "merchant", "teacher", "laborer")
        first_id = len(self.agents)
        for offset in range(births):
            new_id = first_id + offset
            self.agents.append(Agent(id=new_id, name=f"Agent-{new_id:03d}", age=0, age_days=0, x=self.rng.randrange(20), y=self.rng.randrange(20), profession=professions[new_id % len(professions)], money=0, hunger=0.1, energy=0.9, social=0.6, mood=0.6, employed=False))
        for newcomer in self.agents[-births:]:
            for existing in self.agents:
                if existing.id < newcomer.id:
                    self.relationships[(existing.id, newcomer.id)] = 0.5
        self._event("births", count=births, population=len(self.agents))

    def _event(self, kind: str, **data: Any) -> None:
        self.events.append({"tick": self.tick, "kind": kind, **data})

