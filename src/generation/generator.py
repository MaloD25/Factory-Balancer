"""Seeded generator for layered, fictitious production networks."""
from fractions import Fraction
from random import Random

from src.domain.models import Machine, Product, Recipe, Resource, Scenario, amount, count


def generate(
    *, recipe_count: int = 8, depth: int = 3, product_count: int = 2,
    capacity_range: tuple[int, int] = (5, 15), raw_supply: Fraction = Fraction(50),
    transport: Fraction | None = None, machine_budget: int | None = None,
    seed: int | None = None,
) -> Scenario:
    for value in (recipe_count, depth, product_count):
        count(value, positive=True)
    if recipe_count < depth + product_count - 1 or (depth == 1 and recipe_count != product_count):
        raise ValueError("Taille incompatible avec la profondeur et le nombre de produits")
    lower, upper = capacity_range
    count(lower, positive=True)
    count(upper, positive=True)
    if lower > upper:
        raise ValueError("Intervalle de capacités inversé")
    raw_supply = amount(raw_supply)
    rng = Random(seed)
    sizes = [1] * (depth - 1) + [product_count]
    for _ in range(recipe_count - sum(sizes)):
        sizes[rng.randrange(depth - 1)] += 1

    resources = [Resource("matiere", raw_supply, transport)]
    recipes = []
    previous = ["matiere"]
    for level, size in enumerate(sizes, start=1):
        inputs = [{rng.choice(previous)} for _ in range(size)]
        for position, upstream in enumerate(previous):
            inputs[position % size].add(upstream)
        outputs = []
        for position, incoming in enumerate(inputs, start=1):
            key = f"ressource_{level}_{position}"
            resources.append(Resource(key, transport=transport))
            recipes.append(Recipe(
                f"recette_{level}_{position}", "machine", rng.randint(lower, upper),
                {upstream: rng.randint(1, 3) for upstream in sorted(incoming)}, {key: 1},
            ))
            outputs.append(key)
        previous = outputs

    budget = recipe_count * 2 if machine_budget is None else machine_budget
    return Scenario(
        f"Usine fictive générée ({seed})", budget, tuple(resources),
        (Machine("machine", budget),), tuple(recipes), tuple(Product(key) for key in previous),
        {recipe.id: 1 for recipe in recipes} if budget >= recipe_count else {},
    )
