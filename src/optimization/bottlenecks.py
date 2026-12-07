"""Local saturation indicators and optional global sensitivity analysis."""
from dataclasses import dataclass, replace
from fractions import Fraction

from src.domain.models import Configuration, Scenario
from src.simulation.verifier import StepFlow, verify

from .solver import SolveResult, solve


@dataclass(frozen=True)
class StepDiagnostic:
    flow: StepFlow
    saturated: bool
    tight_inputs: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class Sensitivity:
    constraint: str
    increment: Fraction
    status: str
    objective_gain: Fraction | None
    limiting: bool | None


def diagnose_steps(scenario: Scenario, configuration: Configuration) -> dict[str, StepDiagnostic]:
    report = verify(scenario, configuration)
    if not report.feasible:
        raise ValueError("Le diagnostic nécessite une configuration réalisable")
    resources = {resource.id: resource for resource in scenario.resources}
    diagnostics = {}
    for key, step in report.steps.items():
        tight_inputs = {}
        for resource in step.inputs:
            limit = resources[resource]
            flow = report.resources[resource]
            reasons = []
            if not flow.surplus and flow.withdrawn == limit.supply:
                reasons.append("aucune marge dans le bilan d'approvisionnement")
            if limit.transport == flow.consumed + flow.delivered:
                reasons.append("transport saturé")
            if reasons:
                tight_inputs[resource] = tuple(reasons)
        diagnostics[key] = StepDiagnostic(step, bool(step.capacity and not step.remaining), tight_inputs)
    return diagnostics


def analyze_sensitivity(scenario: Scenario, *, time_limit: float = 10) -> tuple[SolveResult, tuple[Sensitivity, ...]]:
    """Compare individual capacity increases against an unrestricted baseline."""
    baseline = solve(scenario, time_limit=time_limit)
    if baseline.status != "optimal":
        return baseline, ()

    results = []

    def compare(label, increment, **changes):
        trial = solve(replace(scenario, **changes), time_limit=time_limit)
        gain = trial.objective - baseline.objective if trial.objective is not None else None
        limiting = True if gain is not None and gain > 0 else None
        if trial.status == "optimal":
            limiting = gain > 0
        results.append(Sensitivity(label, Fraction(increment), trial.status, gain, limiting))

    compare("budget de machines", 1, machine_budget=scenario.machine_budget + 1)
    for position, machine in enumerate(scenario.machines):
        machines = list(scenario.machines)
        machines[position] = replace(machine, available=machine.available + 1)
        compare(f"disponibilité {machine.id}", 1, machines=machines)
    for position, recipe in enumerate(scenario.recipes):
        recipes = list(scenario.recipes)
        recipes[position] = replace(recipe, capacity=recipe.capacity + 1)
        compare(f"capacité de recette {recipe.id}", 1, recipes=recipes)
    produced = {key for recipe in scenario.recipes for key in recipe.outputs}
    for position, resource in enumerate(scenario.resources):
        if resource.supply or resource.id not in produced:
            resources = list(scenario.resources)
            resources[position] = replace(resource, supply=resource.supply + 1)
            compare(f"approvisionnement {resource.id}", 1, resources=resources)
        if resource.transport is not None:
            resources = list(scenario.resources)
            resources[position] = replace(resource, transport=resource.transport + 1)
            compare(f"transport {resource.id}", 1, resources=resources)
    return baseline, tuple(results)
