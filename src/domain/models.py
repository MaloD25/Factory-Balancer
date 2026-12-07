"""Validated production data, with exact rational quantities."""
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Mapping

import networkx as nx


def quantity(value: object) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal, Fraction)):
        raise ValueError(f"Quantité invalide : {value!r}")
    try:
        return Fraction(str(value))
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError(f"Quantité invalide : {value!r}") from error


def amount(value: object, *, positive: bool = False) -> Fraction:
    result = quantity(value)
    if result < 0 or (positive and not result):
        raise ValueError(f"Quantité hors limites : {value!r}")
    return result


def count(value: int, *, positive: bool = False) -> int:
    if type(value) is not int or value < int(positive):
        raise ValueError(f"Nombre entier hors limites : {value!r}")
    return value


def identifier(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Identifiant invalide : {value!r}")
    return value


def quantities(values: Mapping[str, Fraction], *, positive: bool = False) -> Mapping[str, Fraction]:
    return MappingProxyType({identifier(key): amount(value, positive=positive) for key, value in values.items()})


def counts(values: Mapping[str, int]) -> Mapping[str, int]:
    return MappingProxyType({identifier(key): count(value) for key, value in values.items()})


def efficiency(value: object) -> Fraction:
    result = amount(value)
    if result > 1:
        raise ValueError("Le rendement doit être compris entre 0 et 1")
    return result


@dataclass(frozen=True)
class Resource:
    id: str
    supply: Fraction = Fraction(0)
    transport: Fraction | None = None

    def __post_init__(self):
        identifier(self.id)
        object.__setattr__(self, "supply", amount(self.supply))
        if self.transport is not None:
            object.__setattr__(self, "transport", amount(self.transport))


@dataclass(frozen=True)
class Machine:
    id: str
    available: int

    def __post_init__(self):
        identifier(self.id)
        count(self.available)


@dataclass(frozen=True)
class YieldTier:
    threshold: Fraction
    efficiency: Fraction

    def __post_init__(self):
        object.__setattr__(self, "threshold", amount(self.threshold, positive=True))
        object.__setattr__(self, "efficiency", efficiency(self.efficiency))


@dataclass(frozen=True)
class Recipe:
    id: str
    machine: str
    capacity: Fraction
    inputs: Mapping[str, Fraction]
    outputs: Mapping[str, Fraction]
    efficiency: Fraction = Fraction(1)
    tier: YieldTier | None = None

    def __post_init__(self):
        identifier(self.id)
        identifier(self.machine)
        object.__setattr__(self, "capacity", amount(self.capacity, positive=True))
        object.__setattr__(self, "inputs", quantities(self.inputs, positive=True))
        object.__setattr__(self, "outputs", quantities(self.outputs, positive=True))
        object.__setattr__(self, "efficiency", efficiency(self.efficiency))
        if not self.outputs:
            raise ValueError(f"Recette sans sortie : {self.id}")
        if self.tier is not None and not isinstance(self.tier, YieldTier):
            raise ValueError("Palier invalide")


@dataclass(frozen=True)
class Product:
    resource: str
    weight: Fraction = Fraction(1)
    minimum: Fraction = Fraction(0)

    def __post_init__(self):
        identifier(self.resource)
        object.__setattr__(self, "weight", amount(self.weight))
        object.__setattr__(self, "minimum", amount(self.minimum))


def index(entries, attribute: str):
    result = {getattr(entry, attribute): entry for entry in entries}
    if len(result) != len(entries):
        raise ValueError(f"Identifiant en double : {attribute}")
    return result


@dataclass(frozen=True)
class Scenario:
    name: str
    machine_budget: int
    resources: tuple[Resource, ...]
    machines: tuple[Machine, ...]
    recipes: tuple[Recipe, ...]
    products: tuple[Product, ...]
    initial: Mapping[str, int] = field(default_factory=dict)
    activity_scale: int = 100
    recipes_fictitious: bool = True

    def __post_init__(self):
        identifier(self.name)
        count(self.machine_budget)
        count(self.activity_scale, positive=True)
        for key in ("resources", "machines", "recipes", "products"):
            object.__setattr__(self, key, tuple(getattr(self, key)))
        resources = index(self.resources, "id")
        machines = index(self.machines, "id")
        recipes = index(self.recipes, "id")
        products = index(self.products, "resource")
        if not products or not any(product.weight for product in self.products):
            raise ValueError("Au moins un produit doit avoir un poids positif")
        if products.keys() - resources.keys():
            raise ValueError("Produit final inconnu")
        for recipe in self.recipes:
            if recipe.machine not in machines or (recipe.inputs.keys() | recipe.outputs.keys()) - resources.keys():
                raise ValueError(f"Référence inconnue dans la recette {recipe.id}")
        if not nx.is_directed_acyclic_graph(self.graph()):
            raise ValueError("Le réseau de production contient un cycle")
        initial = counts(self.initial)
        object.__setattr__(self, "initial", initial)
        errors = self.allocation_errors(initial)
        if errors:
            raise ValueError("Configuration initiale : " + " / ".join(errors))
        if type(self.recipes_fictitious) is not bool:
            raise ValueError("recipes_fictitious doit être un booléen")

    def graph(self) -> nx.DiGraph:
        graph = nx.DiGraph()
        graph.add_nodes_from(("resource", resource.id) for resource in self.resources)
        for recipe in self.recipes:
            node = ("recipe", recipe.id)
            graph.add_node(node)
            graph.add_edges_from((("resource", key), node) for key in recipe.inputs)
            graph.add_edges_from((node, ("resource", key)) for key in recipe.outputs)
        return graph

    def allocation_errors(self, assignments: Mapping[str, int]) -> list[str]:
        recipes = {recipe.id: recipe for recipe in self.recipes}
        totals = dict.fromkeys((machine.id for machine in self.machines), 0)
        errors = []
        for key, value in assignments.items():
            if key not in recipes:
                errors.append(f"Recette inconnue : {key}")
            elif type(value) is not int or value < 0:
                errors.append(f"Affectation invalide : {key}")
            else:
                totals[recipes[key].machine] += value
        if sum(totals.values()) > self.machine_budget:
            errors.append("Budget global de machines dépassé")
        for machine in self.machines:
            if totals[machine.id] > machine.available:
                errors.append(f"Disponibilité dépassée : {machine.id}")
        return errors


@dataclass(frozen=True)
class Configuration:
    machines: Mapping[str, int]
    activity: Mapping[str, Fraction]
    withdrawn: Mapping[str, Fraction]
    delivered: Mapping[str, Fraction]

    def __post_init__(self):
        # Keep invalid values intact so the verifier can report them.
        for key in ("machines", "activity", "withdrawn", "delivered"):
            object.__setattr__(self, key, MappingProxyType(dict(getattr(self, key))))
