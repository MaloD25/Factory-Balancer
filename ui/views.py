"""French presentation helpers for solver results and production graphs."""
from fractions import Fraction

from graphviz import Digraph, escape, nohtml
import networkx as nx
import pandas as pd
import streamlit as st

from src.visualization.graph import prepare_graph

STATUS = {
    "optimal": "Optimum prouvé",
    "feasible": "Solution réalisable · optimum non prouvé",
    "infeasible": "Problème irréalisable",
    "unknown": "Statut indéterminé",
}

LABELS = {
    "minerai_fer": "Minerai de fer", "minerai_cuivre": "Minerai de cuivre",
    "fer": "Plaques de fer", "cuivre": "Plaques de cuivre",
    "fonte_fer": "Four à fer", "fonte_cuivre": "Four à cuivre",
    "assemblage": "Assemblage de circuits", "matiere": "Matière première",
    "boitiers": "Boîtiers", "decoupe": "Découpe", "concentre": "Concentré",
    "melange": "Mélange", "melangeur": "Mélangeur",
}


def display_name(key):
    return LABELS.get(key, key.replace("_", " ").capitalize())

def number(value):
    if value is None:
        return "—"
    if isinstance(value, Fraction) and value.denominator != 1:
        return str(value) if value.denominator not in (2, 4, 5, 10, 20, 25, 50, 100) else (
            f"{float(value):.2f}".rstrip("0").rstrip(".").replace(".", ",")
        )
    return str(value)


def percent(value):
    return "—" if value is None else f"{float(value):.1f} %".replace(".", ",")


def table(rows, **kwargs):
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", **kwargs)


def resource_rows(report):
    return [{
        "Ressource": display_name(key), "Prélèvement /min": number(flow.withdrawn), "Production /min": number(flow.produced),
        "Consommation /min": number(flow.consumed), "Livraison /min": number(flow.delivered),
        "Surplus /min": number(flow.surplus),
    } for key, flow in report.resources.items()]


def confirmed_nodes(scenario, sensitivity):
    proven = {row.constraint for row in sensitivity if row.limiting is True}
    nodes = set()
    for recipe in scenario.recipes:
        if f"capacité de recette {recipe.id}" in proven or f"disponibilité {recipe.machine}" in proven:
            nodes.add(("recipe", recipe.id))
    for resource in scenario.resources:
        if f"approvisionnement {resource.id}" in proven or f"transport {resource.id}" in proven:
            nodes.add(("resource", resource.id))
    return nodes


def network_dot(scenario, config=None, *, sensitivity=(), product=None, flows=True):
    graph = prepare_graph(scenario, config)
    confirmed = confirmed_nodes(scenario, sensitivity)
    resources = {resource.id: resource for resource in scenario.resources}
    if product is not None:
        target = ("resource", product)
        graph = graph.subgraph(nx.ancestors(graph, target) | {target})
    dot = Digraph(graph_attr={"rankdir": "LR", "bgcolor": "#101722", "pad": "0.28", "ranksep": "0.55"},
                  node_attr={"fontname": "Arial", "fontsize": "11", "style": "rounded,filled", "fontcolor": "#edf2fa"},
                  edge_attr={"fontname": "Arial", "fontsize": "10", "color": "#6097cd", "fontcolor": "#a8ccf5"})
    ids = {node: f"n{i}" for i, node in enumerate(graph)}
    for node, data in graph.nodes(data=True):
        label = display_name(data["label"])
        color, fill, shape = "#7894ad", "#203147", "box"
        if data["kind"] == "recipe":
            color, fill = "#71839b", "#253245"
            label += f"\n{display_name(data['machine'])}"
            if config is not None:
                machines = config.machines.get(node[1], 0)
                label += f" · {machines} {'machine' if machines == 1 else 'machines'}"
                if data["flow"].capacity and not data["flow"].remaining:
                    color = "#ffab68"
        elif data["final"]:
            color, fill, shape = "#5ed7ad", "#194038", "ellipse"
            if config is not None:
                label += f"\n{number(config.delivered.get(node[1], 0))} /min livrées"
        elif graph.in_degree(node) == 0 and label != "Matière première":
            label += "\nMatière première"
        if data["kind"] == "resource" and config is not None:
            limit, flow = resources[node[1]], data["flow"]
            if limit.transport == flow.consumed + flow.delivered or (
                limit.supply and limit.supply == flow.withdrawn and not flow.surplus
            ):
                color = "#ffab68"
        if node in confirmed:
            color = "#ff7d87"
        dot_label = nohtml(r"\n".join(escape(line) for line in label.splitlines()))
        dot.node(ids[node], dot_label, color=color, fillcolor=fill, shape=shape,
                 penwidth="2.4" if node in confirmed else "1.5")
    for start, end, edge in graph.edges(data=True):
        value = edge["flow"]
        label = f"{number(value)} /min" if value is not None and flows else ""
        options = {"style": "dashed", "color": "#71839b"} if value == 0 else {}
        dot.edge(ids[start], ids[end], label=label, **options)
    return dot


def show_network(scenario, configuration, *, sensitivity=()):
    large = len(scenario.recipes) > 15
    products = [item.resource for item in scenario.products]
    product = None
    if large and len(products) > 1:
        product = st.selectbox("Produit à afficher", [*products, None], format_func=lambda value:
                               display_name(value) if value is not None else "Réseau complet")
    dot = network_dot(scenario, configuration, sensitivity=sensitivity, product=product)
    st.graphviz_chart(dot, width="stretch")
    st.caption("Rectangles · ressources et recettes  |  Ellipses vertes · produits finaux  |  "
               "Bleu · flux actif  |  Pointillés · flux nul  |  Orange · capacité saturée  |  Rouge · limite confirmée")
