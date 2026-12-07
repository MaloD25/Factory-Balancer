"""Command-line entry point for Factory Balancer."""
import argparse
import json
from pathlib import Path

from src.benchmark import SEEDS, SIZES, benchmark, measurements_csv
from src.domain.scenario_io import json_value, load_scenario, save_scenario
from src.generation.generator import generate
from src.optimization.bottlenecks import analyze_sensitivity, diagnose_steps
from src.optimization.solver import solve
from src.simulation.verifier import verify


def main():
    parser = argparse.ArgumentParser(description="Équilibrage de réseaux de production")
    commands = parser.add_subparsers(dest="command", required=True)
    optimize = commands.add_parser("solve", help="Résoudre et vérifier un scénario JSON")
    optimize.add_argument("scenario", type=Path)
    optimize.add_argument("--initial", action="store_true", help="Évaluer aussi l'affectation initiale")
    optimize.add_argument("--sensitivity", action="store_true", help="Tester les limites globales")
    optimize.add_argument("--time-limit", type=float, default=10, help="Secondes par résolution")
    create = commands.add_parser("generate", help="Créer un scénario JSON fictif")
    create.add_argument("output", type=Path)
    create.add_argument("--recipes", type=int, default=8)
    create.add_argument("--depth", type=int, default=3)
    create.add_argument("--products", type=int, default=2)
    create.add_argument("--seed", type=int)
    create.add_argument("--capacity", type=int, nargs=2, default=(5, 15), metavar=("MIN", "MAX"))
    create.add_argument("--supply", default="50")
    create.add_argument("--transport")
    create.add_argument("--budget", type=int)
    bench = commands.add_parser("benchmark", help="Mesurer le moteur et exporter un CSV")
    bench.add_argument("--sizes", type=int, nargs="+", default=SIZES)
    bench.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    bench.add_argument("--time-limit", type=float, default=2, help="Secondes par résolution")
    bench.add_argument("--output", type=Path, default=Path("results/benchmark.csv"))
    args = parser.parse_args()
    try:
        if args.command == "benchmark":
            measurements = list(benchmark(args.sizes, args.seeds, time_limit=args.time_limit))
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(measurements_csv(measurements), encoding="utf-8", newline="")
            print(f"{len(measurements)} mesures enregistrées dans {args.output}")
            return 0
        if args.command == "generate":
            scenario = generate(recipe_count=args.recipes, depth=args.depth, product_count=args.products,
                                seed=args.seed, capacity_range=tuple(args.capacity), raw_supply=args.supply,
                                transport=args.transport, machine_budget=args.budget)
            save_scenario(scenario, args.output)
            return 0
        scenario = load_scenario(args.scenario)
        output = {"scenario": scenario.name, "recipes_fictitious": scenario.recipes_fictitious}
        if args.sensitivity:
            result, output["sensitivity"] = analyze_sensitivity(scenario, time_limit=args.time_limit)
        else:
            result = solve(scenario, time_limit=args.time_limit)
        output["optimal_allocation"] = describe(scenario, result)
        if args.initial:
            initial = solve(scenario, fixed_machines=True, time_limit=args.time_limit)
            output["initial_allocation"] = describe(scenario, initial)
        print(json.dumps(json_value(output), ensure_ascii=True, indent=2))
    except (ValueError, OSError, OverflowError) as error:
        parser.error(str(error))
    return 0


def describe(scenario, result):
    description = {"result": result}
    if result.configuration is not None:
        report = verify(scenario, result.configuration)
        description["verification"] = {"feasible": report.feasible, "report": report}
        if report.feasible:
            description["steps"] = diagnose_steps(scenario, result.configuration)
    return description


if __name__ == "__main__":
    raise SystemExit(main())
