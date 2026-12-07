"""Prepare a NetworkX graph for a renderer."""
from src.domain.models import Configuration, Scenario
from src.simulation.verifier import verify


def prepare_graph(scenario: Scenario, configuration: Configuration | None = None):
    graph = scenario.graph()
    report = verify(scenario, configuration) if configuration is not None else None
    if report is not None and not report.feasible:
        raise ValueError("Le graphe de flux nécessite une configuration réalisable")
    products = {product.resource for product in scenario.products}
    for resource in scenario.resources:
        node = ("resource", resource.id)
        graph.nodes[node].update(label=resource.id, kind="resource", final=resource.id in products)
        if report is not None:
            graph.nodes[node]["flow"] = report.resources[resource.id]
    for recipe in scenario.recipes:
        node = ("recipe", recipe.id)
        graph.nodes[node].update(label=recipe.id, kind="recipe", machine=recipe.machine)
        step = report.steps[recipe.id] if report is not None else None
        if step is not None:
            graph.nodes[node]["flow"] = step
        for key, coefficient in recipe.inputs.items():
            graph.edges[("resource", key), node].update(coefficient=coefficient, flow=step.inputs[key] if step else None)
        for key, coefficient in recipe.outputs.items():
            graph.edges[node, ("resource", key)].update(coefficient=coefficient, flow=step.outputs[key] if step else None)
    return graph
