"""Apply the few settings exposed by the interface and evaluate both allocations."""
from dataclasses import dataclass, replace
from fractions import Fraction

from src.domain.models import Scenario
from src.optimization.solver import SolveResult, solve
from src.simulation.verifier import VerificationReport, verify


@dataclass(frozen=True)
class Outcome:
    result: SolveResult
    report: VerificationReport | None


def evaluate(scenario: Scenario) -> tuple[Outcome, Outcome]:
    outcomes = []
    for fixed in (True, False):
        result = solve(scenario, fixed_machines=fixed)
        report = verify(scenario, result.configuration) if result.configuration is not None else None
        outcomes.append(Outcome(result, report))
    return outcomes[0], outcomes[1]


def activate(state, scenario: Scenario) -> bool:
    if state.get("scenario") == scenario:
        return False
    state["scenario"] = scenario
    state["revision"] = state.get("revision", 0) + 1
    for key in ("outcomes", "sensitivity"):
        if key in state:
            del state[key]
    return True


def configure(scenario: Scenario, *, budget, initial, machines, supplies, transport, products) -> Scenario:
    return replace(
        scenario, machine_budget=budget, initial=initial,
        machines=tuple(replace(machine, available=machines[machine.id]) for machine in scenario.machines),
        resources=tuple(replace(resource, supply=supplies.get(resource.id, resource.supply),
                                transport=transport.get(resource.id, resource.transport))
                        for resource in scenario.resources),
        products=tuple(replace(product, weight=products[product.resource][0], minimum=products[product.resource][1])
                       if product.resource in products else product for product in scenario.products),
    )


def growth(before: Fraction, after: Fraction) -> tuple[Fraction, Fraction | None]:
    delta = after - before
    return delta, 100 * delta / before if before else None


def comparison(scenario: Scenario, initial: SolveResult, optimized: SolveResult):
    if initial.configuration is None or optimized.configuration is None:
        return []
    rows = []
    for product in scenario.products:
        resource = product.resource
        before = initial.configuration.delivered.get(resource, Fraction(0))
        after = optimized.configuration.delivered.get(resource, Fraction(0))
        delta, percent = growth(before, after)
        rows.append((resource, before, after, delta, percent))
    return rows
