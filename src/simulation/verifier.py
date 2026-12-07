"""Recompute exact material flows without using the optimization module."""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

import networkx as nx

from src.domain.models import Configuration, Scenario, amount


@dataclass(frozen=True)
class ResourceFlow:
    withdrawn: Fraction
    produced: Fraction
    consumed: Fraction
    delivered: Fraction
    surplus: Fraction


@dataclass(frozen=True)
class StepFlow:
    capacity: Fraction
    activity: Fraction
    utilization: Fraction | None
    remaining: Fraction
    efficiency: Fraction
    inputs: dict[str, Fraction]
    outputs: dict[str, Fraction]


@dataclass(frozen=True)
class VerificationReport:
    errors: tuple[str, ...]
    resources: dict[str, ResourceFlow]
    steps: dict[str, StepFlow]
    failed_checks: tuple[str, ...] = ()

    @property
    def feasible(self) -> bool:
        return not self.errors


def verify(scenario: Scenario, configuration: Configuration) -> VerificationReport:
    errors = scenario.allocation_errors(configuration.machines)
    failed_checks = {"machines"} if errors else set()
    resources = {resource.id: resource for resource in scenario.resources}
    recipes = {recipe.id: recipe for recipe in scenario.recipes}
    products = {product.resource: product for product in scenario.products}

    def reject(check, error):
        failed_checks.add(check)
        errors.append(error)

    def read(values, known, label, check):
        result = defaultdict(Fraction)
        for key, raw in values.items():
            if key not in known:
                reject(check, f"{label} inconnu : {key}")
                continue
            try:
                result[key] = amount(raw)
            except ValueError as error:
                reject(check, f"{label} {key} : {error}")
        return result

    activities = read(configuration.activity, recipes, "Débit", "capacity")
    withdrawals = read(configuration.withdrawn, resources, "Prélèvement", "supply")
    deliveries = read(configuration.delivered, products, "Débit final", "delivery")
    produced, consumed = defaultdict(Fraction), defaultdict(Fraction)
    steps, flows = {}, {}
    for kind, key in nx.topological_sort(scenario.graph()):
        if kind == "resource":
            continue
        recipe = recipes[key]
        activity = activities[key]
        if (activity * scenario.activity_scale).denominator != 1:
            reject("capacity", f"Débit hors grille : {key}")
        assigned = configuration.machines.get(key, 0)
        capacity = recipe.capacity * assigned if type(assigned) is int and assigned >= 0 else Fraction(0)
        if activity > capacity:
            reject("capacity", f"Capacité dépassée : {key}")
        efficiency = recipe.efficiency
        if recipe.tier is not None and activity >= recipe.tier.threshold:
            efficiency = recipe.tier.efficiency
        inputs = {resource: activity * coefficient for resource, coefficient in recipe.inputs.items()}
        outputs = {resource: activity * coefficient * efficiency for resource, coefficient in recipe.outputs.items()}
        for resource, needed in inputs.items():
            consumed[resource] += needed
            if consumed[resource] > withdrawals[resource] + produced[resource]:
                reject("balance", f"Entrée insuffisante pour {key} : {resource}")
        for resource, output in outputs.items():
            produced[resource] += output
        steps[key] = StepFlow(capacity, activity, activity / capacity if capacity else None,
                              capacity - activity, efficiency, inputs, outputs)

    for key, resource in resources.items():
        withdrawn, delivered = withdrawals[key], deliveries[key]
        usage = consumed[key] + delivered
        surplus = withdrawn + produced[key] - usage
        if withdrawn > resource.supply:
            reject("supply", f"Approvisionnement dépassé : {key}")
        if resource.transport is not None and usage > resource.transport:
            reject("transport", f"Transport dépassé : {key}")
        if surplus < 0:
            reject("balance", f"Bilan déficitaire : {key}")
        if key in products and delivered > withdrawn + produced[key] - consumed[key]:
            failed_checks.add("delivery")
        if key in products and delivered < products[key].minimum:
            reject("minimum", f"Minimum de production non atteint : {key}")
        flows[key] = ResourceFlow(withdrawn, produced[key], consumed[key], delivered, surplus)
    return VerificationReport(tuple(errors), flows, steps, tuple(sorted(failed_checks)))
