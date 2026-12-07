"""Repeatable benchmark instances and measured optimization results."""
import csv
from dataclasses import asdict, dataclass, fields
from fractions import Fraction
from io import StringIO
from time import perf_counter

import networkx as nx

from src.generation.generator import generate
from src.optimization.solver import solve
from src.simulation.verifier import verify

SIZES = (5, 10, 20, 50, 100)
SEEDS = (7, 18, 42)


@dataclass(frozen=True)
class Measurement:
    recipes: int
    seed: int
    resources: int
    products: int
    depth: int
    generation_seconds: float
    solve_seconds: float
    verification_seconds: float | None
    status: str
    objective: Fraction | None
    feasible: bool | None
    time_limit_seconds: float


def benchmark(sizes=SIZES, seeds=SEEDS, *, time_limit: float = 2):
    """Yield one row per instance, allowing clients to report progress."""
    seeds = tuple(seeds)
    for size in sizes:
        if type(size) is not int or size < 1:
            raise ValueError("Le nombre de recettes doit être un entier positif")
        for seed in seeds:
            depth = min(size, 5)
            products = min(3, size - depth + 1)
            started = perf_counter()
            scenario = generate(recipe_count=size, depth=depth, product_count=products,
                                seed=seed, raw_supply=size * 100)
            generation = perf_counter() - started
            result = solve(scenario, time_limit=time_limit, workers=1, random_seed=seed)
            verification, feasible = None, None
            if result.configuration is not None:
                started = perf_counter()
                feasible = verify(scenario, result.configuration).feasible
                verification = perf_counter() - started
            yield Measurement(
                len(scenario.recipes), seed, len(scenario.resources), len(scenario.products),
                nx.dag_longest_path_length(scenario.graph()) // 2, generation, result.seconds,
                verification, result.status, result.objective, feasible, time_limit,
            )


def measurements_csv(measurements) -> str:
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=[field.name for field in fields(Measurement)])
    writer.writeheader()
    writer.writerows(map(asdict, measurements))
    return buffer.getvalue()
