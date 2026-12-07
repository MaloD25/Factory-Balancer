"""French presentation helpers for solver results and production graphs."""
from fractions import Fraction

from graphviz import Digraph, escape, nohtml
import networkx as nx
import pandas as pd
import streamlit as st

from src.optimization.bottlenecks import diagnose_steps
from src.visualization.graph import prepare_graph

STATUS = {
    "optimal": "Optimum prouvé",
    "feasible": "Solution réalisable · optimum non prouvé",
    "infeasible": "Problème irréalisable",
    "unknown": "Statut indéterminé",
}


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


def result_status(result):
    label = STATUS[result.status]
    if result.status == "optimal":
        st.success(label)
    elif result.status == "infeasible":
        st.error(label)
    else:
        st.warning(label)
    if result.status == "unknown":
        st.caption("Le solveur n’a conclu ni à la faisabilité ni à l’impossibilité dans le temps imparti.")


def result_metrics(outcome):
    result = outcome.result
    result_status(result)
    config = result.configuration
    score, machines, duration = st.columns(3)
    score.metric("Score pondéré", number(result.objective))
    machines.metric("Machines affectées", sum(config.machines.values()) if config is not None else "—")
    duration.metric("Temps CP-SAT", f"{result.seconds:.3f} s")
    if config is not None:
        table([{"Produit": key, "Livraison /min": number(value)} for key, value in config.delivered.items()])


def step_rows(scenario, outcome):
    if outcome.report is None:
        return []
    diagnostics = diagnose_steps(scenario, outcome.result.configuration) if outcome.report.feasible else {}
    return [{
        "Recette": key, "Machines": outcome.result.configuration.machines.get(key, 0),
        "Activité (cycles/min)": number(step.activity), "Capacité": number(step.capacity),
        "Utilisation": percent(None if step.utilization is None else step.utilization * 100),
        "Marge": number(step.remaining), "Rendement": percent(step.efficiency * 100),
        "État": "Saturée" if key in diagnostics and diagnostics[key].saturated else "—",
        "Entrées à la limite": ", ".join(diagnostics[key].tight_inputs) if key in diagnostics else "—",
    } for key, step in outcome.report.steps.items()]


def resource_rows(report):
    return [{
        "Ressource": key, "Prélèvement /min": number(flow.withdrawn), "Production /min": number(flow.produced),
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
    if product is not None:
        target = ("resource", product)
        graph = graph.subgraph(nx.ancestors(graph, target) | {target})
    dot = Digraph(graph_attr={"rankdir": "LR", "bgcolor": "#101722", "pad": "0.28", "ranksep": "0.55"},
                  node_attr={"fontname": "Arial", "fontsize": "11", "style": "rounded,filled", "fontcolor": "#edf2fa"},
                  edge_attr={"fontname": "Arial", "fontsize": "10", "color": "#6097cd", "fontcolor": "#a8ccf5"})
    ids = {node: f"n{i}" for i, node in enumerate(graph)}
    for node, data in graph.nodes(data=True):
        label = data["label"]
        color, fill, shape = "#7894ad", "#203147", "box"
        if data["kind"] == "recipe":
            color, fill = "#71839b", "#253245"
            label += f"\n{data['machine']}"
            if config is not None:
                label += f" · {config.machines.get(node[1], 0)} machine(s)"
                if data["flow"].capacity and not data["flow"].remaining:
                    color = "#ffab68"
        elif data["final"]:
            color, fill, shape = "#5ed7ad", "#194038", "ellipse"
            if config is not None:
                label += f"\n{number(config.delivered.get(node[1], 0))} /min livrées"
        elif graph.in_degree(node) == 0:
            label += "\nMatière première"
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


def show_network(scenario, configuration, *, key, sensitivity=()):
    large = len(scenario.recipes) > 15
    products = [item.resource for item in scenario.products]
    product = st.selectbox("Périmètre du graphe", [None, *products], index=1 if large else 0,
                           format_func=lambda value: value if value is not None else "Réseau complet", key=f"{key}_scope")
    flows = st.checkbox("Afficher les débits sur les flèches", value=not large, key=f"{key}_flows")
    dot = network_dot(scenario, configuration, sensitivity=sensitivity, product=product, flows=flows)
    st.graphviz_chart(dot, width="stretch")
    st.caption("Rectangles · ressources et recettes  |  Ellipses vertes · produits finaux  |  "
               "Bleu · flux actif  |  Pointillés · flux nul  |  Orange · capacité saturée  |  Rouge · limite confirmée")
    st.download_button("Télécharger le graphe DOT", dot.source, "reseau.dot", key=f"{key}_download")
