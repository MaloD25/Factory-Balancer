"""Integer CP-SAT formulation of the steady-state production problem."""
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, lcm

from ortools.sat.python import cp_model

from src.domain.models import Configuration, Scenario


@dataclass(frozen=True)
class SolveResult:
    status: str
    seconds: float
    configuration: Configuration | None
    objective: Fraction | None


def solve(
    scenario: Scenario, *, fixed_machines: bool = False, time_limit: float = 10,
    workers: int = 0, random_seed: int = 1,
) -> SolveResult:
    if not isfinite(time_limit) or time_limit <= 0:
        raise ValueError("Le temps limite doit être fini et strictement positif")
    model = cp_model.CpModel()
    scale = scenario.activity_scale
    machine_limits = {machine.id: machine.available for machine in scenario.machines}
    assignments, activities = {}, {}
    sources = {resource.id: [] for resource in scenario.resources}
    uses = {resource.id: [] for resource in scenario.resources}

    for recipe in scenario.recipes:
        limit = min(scenario.machine_budget, machine_limits[recipe.machine])
        capacity = recipe.capacity * scale
        maximum = int(capacity * limit)
        assigned = model.new_int_var(0, limit, f"machines:{recipe.id}")
        activity = model.new_int_var(0, maximum, f"activité:{recipe.id}")
        assignments[recipe.id], activities[recipe.id] = assigned, activity
        model.add(capacity.denominator * activity <= capacity.numerator * assigned)
        if fixed_machines:
            model.add(assigned == scenario.initial.get(recipe.id, 0))

        for key, coefficient in recipe.inputs.items():
            uses[key].append((activity, coefficient / scale))

        regimes = [(activity, recipe.efficiency)]
        if recipe.tier is not None:
            threshold = recipe.tier.threshold * scale
            first_high = -(-threshold.numerator // threshold.denominator)
            high = model.new_bool_var(f"palier:{recipe.id}")
            high_activity = model.new_int_var(0, maximum, f"activité haute:{recipe.id}")
            low_activity = model.new_int_var(0, maximum, f"activité basse:{recipe.id}")
            model.add(activity == high_activity + low_activity)
            model.add(activity >= first_high).only_enforce_if(high)
            model.add(activity < first_high).only_enforce_if(~high)
            model.add(low_activity == 0).only_enforce_if(high)
            model.add(high_activity == 0).only_enforce_if(~high)
            regimes = [(low_activity, recipe.efficiency), (high_activity, recipe.tier.efficiency)]
        for key, coefficient in recipe.outputs.items():
            for regime_activity, efficiency in regimes:
                sources[key].append((regime_activity, coefficient * efficiency / scale, maximum))

    model.add(sum(assignments.values()) <= scenario.machine_budget)
    for key, limit in machine_limits.items():
        model.add(sum(assignments[r.id] for r in scenario.recipes if r.machine == key) <= limit)

    products = {product.resource: product for product in scenario.products}
    withdrawals, deliveries, units, objective_terms = {}, {}, {}, []
    for resource in scenario.resources:
        key = resource.id
        product = products.get(key)
        ratios = [resource.supply, *(ratio for _, ratio, _ in sources[key]), *(ratio for _, ratio in uses[key])]
        if resource.transport is not None:
            ratios.append(resource.transport)
        if product is not None:
            ratios.append(product.minimum)
        unit = lcm(*(ratio.denominator for ratio in ratios))
        units[key] = unit
        supply = int(resource.supply * unit)
        withdrawal = model.new_int_var(0, supply, f"prélèvement:{key}")
        withdrawals[key] = withdrawal
        output_limit = supply + sum(maximum * int(ratio * unit) for _, ratio, maximum in sources[key])
        delivery = 0
        if product is not None:
            delivery = model.new_int_var(0, output_limit, f"livraison:{key}")
            deliveries[key] = delivery
            model.add(delivery >= int(product.minimum * unit))
            objective_terms.append((delivery, product.weight / unit))
        consumed = sum(var * int(ratio * unit) for var, ratio in uses[key]) + delivery
        produced = sum(var * int(ratio * unit) for var, ratio, _ in sources[key])
        model.add(consumed <= withdrawal + produced)
        if resource.transport is not None:
            model.add(consumed <= int(resource.transport * unit))

    objective_unit = lcm(*(ratio.denominator for _, ratio in objective_terms))
    score = sum(var * int(ratio * objective_unit) for var, ratio in objective_terms)
    model.maximize(score * (scenario.machine_budget + 1) - sum(assignments.values()))
    validation_error = model.validate()
    if validation_error:
        raise ValueError(f"Modèle CP-SAT invalide : {validation_error}")
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = random_seed
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        names = {cp_model.INFEASIBLE: "infeasible", cp_model.UNKNOWN: "unknown"}
        if status not in names:
            raise RuntimeError(f"Statut CP-SAT inattendu : {solver.status_name(status)}")
        return SolveResult(names[status], solver.wall_time, None, None)

    configuration = Configuration(
        {key: solver.value(var) for key, var in assignments.items()},
        {key: Fraction(solver.value(var), scale) for key, var in activities.items()},
        {key: Fraction(solver.value(var), units[key]) for key, var in withdrawals.items()},
        {key: Fraction(solver.value(var), units[key]) for key, var in deliveries.items()},
    )
    objective = sum((p.weight * configuration.delivered[p.resource] for p in scenario.products), Fraction(0))
    return SolveResult("optimal" if status == cp_model.OPTIMAL else "feasible", solver.wall_time, configuration, objective)
