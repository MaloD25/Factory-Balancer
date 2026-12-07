"""Application operations shared by Streamlit pages."""
from dataclasses import dataclass
from fractions import Fraction
import json

from src.domain.models import Scenario
from src.domain.scenario_io import json_value, parse_json, scenario_from_data
from src.optimization.solver import SolveResult
from src.simulation.verifier import VerificationReport, verify


@dataclass(frozen=True)
class Outcome:
    result: SolveResult
    report: VerificationReport | None


def inspect(scenario: Scenario, result: SolveResult) -> Outcome:
    report = verify(scenario, result.configuration) if result.configuration is not None else None
    return Outcome(result, report)


def activate(state, scenario: Scenario) -> bool:
    if state.get("scenario") == scenario:
        return False
    state["scenario"] = scenario
    state["revision"] = state.get("revision", 0) + 1
    for key in ("optimized", "initial", "manual", "sensitivity"):
        if key in state:
            del state[key]
    return True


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


TABLES = {
    "resources": {"id": "Ressource", "supply": "Approvisionnement /min", "transport": "Transport /min"},
    "machines": {"id": "Type", "available": "Disponibles"},
    "recipes": {"id": "Recette", "machine": "Type de machine", "capacity": "Cycles/min par machine",
                "inputs": "Entrées JSON", "outputs": "Sorties JSON", "efficiency": "Rendement",
                "threshold": "Seuil (cycles/min)", "tier_efficiency": "Rendement au seuil",
                "initial": "Machines initiales"},
    "products": {"resource": "Ressource", "weight": "Poids", "minimum": "Minimum /min"},
}


def editor_rows(scenario: Scenario, section: str):
    data = json_value(scenario)
    rows = []
    for item in data[section]:
        if section == "recipes":
            tier = item.pop("tier") or {}
            item.update(threshold=tier.get("threshold"), tier_efficiency=tier.get("efficiency"),
                        initial=data["initial"].get(item["id"], 0))
            for key in ("inputs", "outputs"):
                item[key] = json.dumps(item[key], ensure_ascii=False)
        rows.append({key: str(item[key]) if item.get(key) is not None else "" for key in TABLES[section]})
    return rows


def edited_scenario(name, budget, scale, fictitious, tables) -> Scenario:
    document = {"name": name, "machine_budget": budget, "activity_scale": scale,
                "recipes_fictitious": fictitious, "initial": {}}

    def integer(text, label):
        try:
            return int(text)
        except (ValueError, TypeError) as error:
            raise ValueError(f"{label} doit être un entier.") from error

    for section, rows in tables.items():
        document[section] = []
        for number, row in enumerate(rows, start=1):
            values = {key: str(row[key]).strip() if row.get(key) is not None else "" for key in TABLES[section]}
            identifier = values.pop("resource" if section == "products" else "id")
            label = identifier or f"ligne {number}"
            try:
                if section == "resources":
                    item = dict(id=identifier, supply=values["supply"] or "0", transport=values["transport"] or None)
                elif section == "machines":
                    item = dict(id=identifier, available=integer(values["available"], "Disponibles"))
                elif section == "products":
                    item = dict(resource=identifier, weight=values["weight"] or "1", minimum=values["minimum"] or "0")
                else:
                    item = dict(id=identifier, machine=values["machine"], capacity=values["capacity"],
                                efficiency=values["efficiency"] or "1")
                    if values["threshold"] or values["tier_efficiency"]:
                        item["tier"] = dict(threshold=values["threshold"], efficiency=values["tier_efficiency"])
                    document["initial"][identifier] = integer(values["initial"] or "0", "Machines initiales")
                    for key in ("inputs", "outputs"):
                        item[key] = parse_json(values[key] or "{}")
                        if not isinstance(item[key], dict):
                            raise ValueError(f"{TABLES[section][key]} doit être un objet JSON.")
                document[section].append(item)
            except ValueError as error:
                raise ValueError(f"{label} — {error}") from error
    return scenario_from_data(document)
