from dataclasses import replace
from fractions import Fraction as F
from itertools import product
from pathlib import Path

import networkx as nx
import pytest

from src.domain.models import Configuration, Machine, Product, Recipe, Resource, Scenario, YieldTier
from src.domain.scenario_io import load_scenario, save_scenario
from src.generation.generator import generate
from src.optimization.bottlenecks import analyze_sensitivity, diagnose_steps
from src.optimization.solver import solve
from src.simulation.verifier import verify
from src.visualization.graph import prepare_graph


DATA = Path(__file__).resolve().parents[1] / "data" / "scenarios"


def scenario(number):
    return load_scenario(next(DATA.glob(f"{number:02d}-*.json")))


@pytest.mark.parametrize(("number", "initial", "objective"), [
    (1, 40, 60), (2, 24, 24), (3, 80, 85), (4, 15, F(75, 4)), (5, 6, 6),
])
def test_predefined_scenarios(number, initial, objective):
    factory = scenario(number)
    for fixed, expected in ((True, initial), (False, objective)):
        result = solve(factory, fixed_machines=fixed)
        assert result.status == "optimal"
        assert result.seconds >= 0
        assert result.objective == expected
        assert verify(factory, result.configuration).feasible


def test_reference_allocation_and_graph():
    factory = scenario(1)
    result = solve(factory)
    assert result.configuration.machines == {"fonte_fer": 1, "fonte_cuivre": 3, "assemblage": 2}
    graph = prepare_graph(factory, result.configuration)
    assert nx.is_directed_acyclic_graph(graph)
    edge = (("resource", "cuivre"), ("recipe", "assemblage"))
    assert graph.edges[edge]["flow"] == 180
    diagnostics = diagnose_steps(factory, result.configuration)
    assert diagnostics["fonte_fer"].flow.remaining == 0
    assert diagnostics["assemblage"].flow.utilization == 1


def test_multi_product_weights_and_minimum():
    factory = scenario(3)
    solution = solve(factory)
    assert solution.configuration.delivered == {"boitiers": 25, "connecteurs": 10}
    impossible = replace(factory, products=(Product("boitiers", 3, 31), Product("connecteurs")))
    assert solve(impossible).status == "infeasible"
    assert solve(impossible).configuration is None


def test_resource_transport_and_machine_limits():
    factory = scenario(5)
    assert solve(replace(factory, resources=(Resource("eau", 7), *factory.resources[1:]))).objective == F(7, 2)
    assert solve(replace(factory, resources=(*factory.resources[:2], Resource("solution", transport=4)))).objective == 4
    reference = scenario(1)
    scarce = replace(reference, machines=(Machine("four", 2), Machine("assembleur", 6)), initial={})
    assert solve(scarce).objective == 20
    baseline, sensitivity = analyze_sensitivity(factory)
    assert baseline.objective == 6
    assert all(item.limiting is False for item in sensitivity)
    weaker_transport = replace(factory, resources=(*factory.resources[:2], Resource("solution", transport=5)))
    _, sensitivity = analyze_sensitivity(weaker_transport)
    assert next(item for item in sensitivity if item.constraint == "transport solution").objective_gain == 1


def test_validation():
    factory = scenario(1)
    with pytest.raises(ValueError, match="cycle"):
        replace(factory, recipes=(*factory.recipes, Recipe("retour", "four", 1, {"circuits": 1}, {"fer": 1})))
    with pytest.raises(ValueError, match="double"):
        replace(factory, resources=(*factory.resources, factory.resources[0]))
    with pytest.raises(ValueError, match="initiale"):
        replace(factory, initial={"fonte_fer": 7})
    with pytest.raises(ValueError, match="inconnue"):
        replace(factory, recipes=(replace(factory.recipes[0], machine="missing"),))
    for value in (True, "NaN", -1, "1/0"):
        with pytest.raises(ValueError):
            Resource("raw", value)
    with pytest.raises(ValueError, match="rendement"):
        replace(factory.recipes[0], efficiency="3/2")


def test_verifier_rejects_bad_announcement_and_limits():
    factory = scenario(1)
    valid = solve(factory).configuration
    wrong = replace(valid, machines={**valid.machines, "assemblage": 1},
                    activity={**valid.activity, "fonte_fer": "6001/120"},
                    withdrawn={"minerai_cuivre": 361}, delivered={"circuits": 100})
    report = verify(factory, wrong)
    assert not report.feasible
    assert any("Capacité dépassée" in error for error in report.errors)
    assert any("Approvisionnement dépassé" in error for error in report.errors)
    assert any("hors grille" in error for error in report.errors)
    assert "Bilan déficitaire : circuits" in report.errors
    transport = verify(scenario(5), Configuration({"melange": 1}, {"melange": 7},
                       {"eau": 14, "sel": 7}, {"solution": 7}))
    assert "Transport dépassé : solution" in transport.errors


def test_efficiency_switch_with_exact_fractions():
    factory = Scenario("Palier", 1, (Resource("raw", 2), Resource("out")), (Machine("m", 1),),
                       (Recipe("r", "m", 2, {"raw": 1}, {"out": "2/7"}, "1/2", YieldTier("5/6", "3/4")),),
                       (Product("out"),), activity_scale=3)
    for activity, efficiency, output in [(F(2, 3), F(1, 2), F(2, 21)), (F(1), F(3, 4), F(3, 14))]:
        config = Configuration({"r": 1}, {"r": activity}, {"raw": activity}, {"out": output})
        report = verify(factory, config)
        assert report.feasible and report.steps["r"].efficiency == efficiency
        available = replace(factory, resources=(Resource("raw", activity), Resource("out")))
        assert solve(available).objective == output
    aligned = replace(factory, recipes=(replace(factory.recipes[0], tier=YieldTier(1, "3/4")),))
    assert verify(aligned, config).steps["r"].efficiency == F(3, 4)
    assert not verify(aligned, replace(config, delivered={"out": "1/4"})).feasible


@pytest.mark.parametrize("supply,transport,budget", [(2, 4, 3), (3, 2, 2), (4, 5, 4), (0, 3, 3)])
def test_against_exhaustive_search(supply, transport, budget):
    factory = Scenario("Exhaustif", budget, (Resource("raw", supply, transport), Resource("a"), Resource("b")),
                       (Machine("m", 3),),
                       (Recipe("a", "m", 1, {"raw": 1}, {"a": 1}),
                        Recipe("b", "m", 2, {"raw": 2}, {"b": 1}, "1/2", YieldTier(2, 1))),
                       (Product("a", "3/2"), Product("b", 2)), activity_scale=1)
    best = (F(-1), 0)
    for ma, mb, a, b in product(range(4), range(4), range(4), range(7)):
        if ma + mb > min(3, budget) or a > ma or b > 2 * mb or a + 2 * b > min(supply, transport):
            continue
        best = max(best, (F(3, 2) * a + (2 * b if b >= 2 else b), -(ma + mb)))
    result = solve(factory)
    assert result.status == "optimal"
    assert (result.objective, -sum(result.configuration.machines.values())) == best
    assert verify(factory, result.configuration).feasible


def test_generation_and_json_roundtrip(tmp_path):
    options = dict(recipe_count=12, depth=4, product_count=3, capacity_range=(2, 6),
                   raw_supply="35/2", transport=20, seed=18)
    generated = generate(**options)
    assert generate(**options) == generated
    assert generate(**{**options, "seed": 19}) != generated
    assert len(generated.recipes) == 12 and len(generated.products) == 3
    assert nx.dag_longest_path_length(generated.graph()) == 8
    assert all(2 <= recipe.capacity <= 6 for recipe in generated.recipes)
    path = tmp_path / "scenario.json"
    save_scenario(generated, path)
    assert load_scenario(path) == generated
    result = solve(generated)
    assert result.status == "optimal" and verify(generated, result.configuration).feasible
    with pytest.raises(ValueError):
        generate(recipe_count=3, depth=3, product_count=3)
