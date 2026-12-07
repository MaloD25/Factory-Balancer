from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import csv
import io

import pytest
from streamlit.testing.v1 import AppTest

from src.benchmark import benchmark, measurements_csv
from src.domain.models import Product
from src.domain.scenario_io import load_scenario, parse_scenario, scenario_json
from src.optimization.bottlenecks import analyze_sensitivity
from src.optimization.solver import SolveResult, solve
from src.simulation.verifier import verify
from ui.views import network_dot
from ui.workflow import TABLES, activate, comparison, edited_scenario, editor_rows, growth

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "scenarios"


def factory(number=1):
    return load_scenario(next(DATA.glob(f"{number:02d}-*.json")))


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


def navigate(app, label):
    app.radio[0].set_value(label).run()
    assert not app.exception


def test_editor_and_json_roundtrip():
    scenario = factory(4)
    draft = {section: editor_rows(scenario, section) for section in TABLES}
    assert edited_scenario(scenario.name, scenario.machine_budget, scenario.activity_scale, True, draft) == scenario
    draft["resources"][0].update(supply="35/2", transport="50")
    draft["recipes"][0].update(inputs='{"roche": 0.125}', capacity="18")
    draft["products"][0].update(weight="2/3", minimum="1.5")
    edited = edited_scenario("Atelier modifié", 4, 100, True, draft)
    assert edited.resources[0].supply == Fraction(35, 2)
    assert edited.recipes[0].inputs["roche"] == Fraction(1, 8)
    assert edited.products[0].minimum == Fraction(3, 2)
    assert parse_scenario(scenario_json(edited).encode("utf-8-sig")) == edited
    with pytest.raises(ValueError, match="dupliquée"):
        parse_scenario('{"name": "a", "name": "b"}')
    with pytest.raises(ValueError, match="cycle"):
        draft["recipes"][0]["inputs"] = '{"cristaux": 1}'
        edited_scenario("Cycle", 4, 100, True, draft)


def test_comparison_multi_product_and_zero():
    scenario = factory(3)
    initial = solve(scenario, fixed_machines=True)
    optimized = solve(scenario)
    assert comparison(scenario, initial, optimized) == [
        ("boitiers", 20, 25, 5, 25), ("connecteurs", 20, 10, -10, -50),
    ]
    assert growth(initial.objective, optimized.objective) == (5, Fraction(25, 4))
    assert growth(Fraction(0), Fraction(2)) == (2, None)
    assert growth(Fraction(6), Fraction(6)) == (0, 0)
    assert comparison(scenario, SolveResult("unknown", 1, None, None), optimized) == []


def test_graph_flux_saturation_and_confirmed_limits():
    scenario = factory()
    result = solve(scenario)
    dot = network_dot(scenario, result.configuration).source
    assert "rankdir=LR" in dot and "180 /min" in dot and "3 machine(s)" in dot
    assert "#ffab68" in dot and "#ff7d87" not in dot

    scenario = factory(5)
    resources = (*scenario.resources[:-1], replace(scenario.resources[-1], transport=5))
    scenario = replace(scenario, resources=resources)
    result, sensitivity = analyze_sensitivity(scenario)
    dot = network_dot(scenario, result.configuration, sensitivity=sensitivity, product="solution").source
    assert "#ff7d87" in dot and "5 /min" in dot
    assert "shape=ellipse" in dot


def test_benchmark_measures_and_exports():
    rows = list(benchmark((5, 10), (7,), time_limit=2))
    assert [row.recipes for row in rows] == [5, 10]
    assert all(row.depth == 5 and row.seed == 7 for row in rows)
    assert all(row.generation_seconds > 0 and row.solve_seconds > 0 for row in rows)
    assert all(row.status in {"optimal", "feasible"} and row.feasible and
               row.verification_seconds > 0 and row.objective is not None for row in rows)
    records = list(csv.DictReader(io.StringIO(measurements_csv(rows))))
    assert records[0]["recipes"] == "5" and records[1]["time_limit_seconds"] == "2"


@pytest.mark.parametrize("status", ["infeasible", "unknown"])
def test_benchmark_without_solution(monkeypatch, status):
    monkeypatch.setattr("src.benchmark.solve", lambda *_, **__: SolveResult(status, 1, None, None))
    row, = benchmark((5,), (7,), time_limit=2)
    assert row.status == status
    assert row.objective is row.feasible is row.verification_seconds is None


def test_verification_check_categories():
    scenario = factory()
    result = solve(scenario)
    wrong = replace(result.configuration, delivered={"circuits": 65})
    report = verify(scenario, wrong)
    assert not report.feasible
    assert {"balance", "delivery"}.issubset(report.failed_checks)


def test_activation_discards_only_scenario_specific_results():
    scenario = factory()
    state = {}
    assert activate(state, scenario)
    state.update(optimized=1, initial=2, manual=3, sensitivity=4, benchmark_results=5)
    assert not activate(state, scenario) and state["optimized"] == 1
    assert activate(state, replace(scenario, machine_budget=7))
    assert set(state) == {"scenario", "revision", "benchmark_results"}
    assert state["revision"] == 2


def test_streamlit_reference_navigation_and_invalidation():
    app = AppTest.from_file(str(ROOT / "ui/app.py"), default_timeout=20).run()
    click(app, "Analyser le scénario actif")
    assert app.radio[0].value == "Optimisation"
    click(app, "Lancer l’optimisation")
    assert app.session_state.optimized.result.objective == 60
    assert app.session_state.optimized.report.feasible
    navigate(app, "Simulation et vérification")
    click(app, "Évaluer et vérifier")
    assert app.session_state.manual.result.objective == 40
    navigate(app, "Comparaison")
    click(app, "Comparer les configurations")
    assert app.session_state.initial.result.objective == 40
    assert app.session_state.optimized.result.objective == 60
    navigate(app, "Configuration")
    next(widget for widget in app.number_input if widget.label == "Budget de machines").set_value(7)
    click(app, "Valider les modifications")
    assert app.session_state.scenario.machine_budget == 7
    assert all(key not in app.session_state for key in ("optimized", "initial", "manual", "sensitivity"))
    navigate(app, "Optimisation")
    assert app.info


def test_streamlit_infeasible_and_performance_page():
    app = AppTest.from_file(str(ROOT / "ui/app.py"), default_timeout=20).run()
    scenario = replace(factory(), products=(Product("circuits", 1, 61),))
    activate(app.session_state, scenario)
    navigate(app, "Optimisation")
    click(app, "Lancer l’optimisation")
    assert app.session_state.optimized.result.status == "infeasible"
    assert app.error[0].value == "Problème irréalisable"
    navigate(app, "Performances")
    app.multiselect[0].set_value([5])
    app.multiselect[1].set_value([7])
    click(app, "Lancer le benchmark")
    assert app.session_state.benchmark_results[0].feasible is True
