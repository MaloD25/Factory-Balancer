"""JSON scenario input and output."""
import json
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from .models import Machine, Product, Recipe, Resource, Scenario, YieldTier


def load_scenario(path: str | Path) -> Scenario:
    return parse_scenario(Path(path).read_bytes())


def parse_json(content: str | bytes):
    def unique_fields(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Clé JSON dupliquée")
        return result

    if isinstance(content, bytes):
        content = content.decode("utf-8-sig")
    return json.loads(content, parse_float=Decimal, object_pairs_hook=unique_fields)


def parse_scenario(content: str | bytes) -> Scenario:
    return scenario_from_data(parse_json(content))


def scenario_from_data(data: object) -> Scenario:
    if not isinstance(data, dict):
        raise ValueError("Le scénario JSON doit être un objet")
    data = data.copy()
    try:
        for field, model in (("resources", Resource), ("machines", Machine), ("products", Product)):
            data[field] = tuple(model(**entry) for entry in data[field])
        recipes = []
        for entry in data["recipes"]:
            if entry.get("tier") is not None:
                entry = {**entry, "tier": YieldTier(**entry["tier"])}
            recipes.append(Recipe(**entry))
        data["recipes"] = tuple(recipes)
        return Scenario(**data)
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"Structure de scénario JSON invalide : {error}") from error


def json_value(value):
    if isinstance(value, Fraction):
        return value.numerator if value.denominator == 1 else str(value)
    if is_dataclass(value):
        return {key.name: json_value(getattr(value, key.name)) for key in fields(value)}
    if isinstance(value, Mapping):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_value(item) for item in value]
    return value


def scenario_json(scenario: Scenario) -> str:
    return json.dumps(json_value(scenario), indent=2, ensure_ascii=False) + "\n"


def save_scenario(scenario: Scenario, path: str | Path) -> None:
    Path(path).write_text(scenario_json(scenario), encoding="utf-8")
