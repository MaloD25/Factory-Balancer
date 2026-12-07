"""The three pages used in the classroom demonstration."""
from itertools import cycle
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src.generation.generator import generate
from src.optimization.bottlenecks import analyze_sensitivity
from ui.views import STATUS, display_name, number, percent, resource_rows, show_network, table
from ui.workflow import activate, comparison, configure, evaluate, growth

BENCHMARK = Path(__file__).resolve().parents[1] / "results" / "benchmark.csv"
DESCRIPTIONS = {
    "01-electronique": "Répartir six machines entre le fer, le cuivre et l’assemblage de circuits.",
    "02-multiniveau": "Suivre les flux sur plusieurs étapes de fabrication.",
    "03-produits-partages": "Partager une matière entre deux produits de priorités différentes.",
    "04-rendements": "Observer l’effet des pertes et d’un seuil de rendement.",
    "05-transport": "Observer deux limites simultanées : l’eau disponible et le transport.",
}
COLORS = ["#80b7ff", "#ffab68"]


def select_scenario(catalog, key):
    activate(st.session_state, catalog[key])
    st.session_state.source = key


def open_scenario(catalog, key):
    select_scenario(catalog, key)
    st.session_state.page = "Optimisation"


def home(catalog):
    with st.container(key="hero"):
        st.title("Factory Balancer")
        st.write("Une usine transforme des matières premières en produits. Une mauvaise répartition des machines "
                 "limite le débit. Factory Balancer cherche la meilleure affectation sous les contraintes de l’usine.")
    st.subheader("Quatre notions")
    for column, (title, text) in zip(st.columns(4), (
        ("Flux", "Quantité de matière qui circule par minute."),
        ("Capacité", "Débit maximal d’un poste ou d’un transport."),
        ("Goulot", "Limite dont la hausse peut améliorer la production."),
        ("Optimisation", "Recherche de la meilleure répartition possible."),
    ), strict=True):
        column.markdown(f"**{title}**")
        column.caption(text)
    st.subheader("Choisir un scénario")
    names = list(catalog)
    for offset in range(0, len(names), 2):
        for column, key in zip(st.columns(2), names[offset:offset + 2]):
            with column.container(border=True):
                st.markdown(f"**{catalog[key].name}**")
                st.caption(DESCRIPTIONS[key])
                st.button("Ouvrir", key=f"home_{key}", on_click=open_scenario, args=(catalog, key))
    st.caption("Les recettes de démonstration sont fictives et inspirées de Factorio.")


def choose_scenario(catalog):
    state = st.session_state
    source = state.source
    options = list(catalog) if source is not None else [None, *catalog]

    def change():
        key = state.preset_choice
        if key is not None:
            select_scenario(catalog, key)

    if state.get("preset_choice") != source:
        state.preset_choice = source
    st.selectbox("Scénario", options, key="preset_choice", on_change=change,
                 format_func=lambda key: catalog[key].name if key is not None else state.scenario.name)
    with st.expander("Générer une usine"):
        with st.form("generator"):
            cols = st.columns(3)
            recipes = cols[0].number_input("Nombre de recettes", 3, 30, 8)
            products = cols[1].number_input("Produits finaux", 1, 2, 1)
            seed = cols[2].number_input("Graine", 0, 2147483647, 18, help="Même graine et mêmes paramètres, même usine.")
            if st.form_submit_button("Générer"):
                depth = min(3, recipes - products + 1)
                scenario = generate(recipe_count=recipes, depth=depth, product_count=products, seed=seed,
                                    raw_supply=recipes * 20)
                if activate(state, scenario) or source is not None:
                    state.source = None
                    st.rerun()


def configuration(scenario, revision):
    generated = {key for recipe in scenario.recipes for key in recipe.outputs}
    budget = st.number_input("Budget maximal de machines", min_value=0, value=scenario.machine_budget)
    initial, machines, supplies, transport, products = {}, {}, {}, {}, {}
    with st.expander("Affectation initiale et limites de l’usine"):
        first, second = st.columns(2)
        with first:
            st.markdown("**Machines par recette au départ**")
            for recipe in scenario.recipes:
                initial[recipe.id] = st.number_input(display_name(recipe.id), min_value=0,
                                                     value=scenario.initial.get(recipe.id, 0),
                                                     key=f"initial_{revision}_{recipe.id}")
        with second:
            st.markdown("**Disponibilités par type**")
            for machine in scenario.machines:
                machines[machine.id] = st.number_input(display_name(machine.id), min_value=0,
                                                       value=machine.available, key=f"machine_{revision}_{machine.id}")
            st.markdown("**Matières disponibles par minute**")
            for resource in scenario.resources:
                if resource.id not in generated or resource.supply:
                    supplies[resource.id] = st.text_input(display_name(resource.id), str(resource.supply),
                                                         key=f"supply_{revision}_{resource.id}").strip()
        st.markdown("**Limites de transport par minute**")
        for column, resource in zip(cycle(st.columns(3)), scenario.resources):
            label = f"Transport · {display_name(resource.id)}"
            transport[resource.id] = column.text_input(
                label, "" if resource.transport is None else str(resource.transport),
                placeholder="Sans limite", key=f"transport_{revision}_{resource.id}",
            ).strip() or None
    if len(scenario.products) > 1:
        with st.expander("Priorités et minimums des produits", expanded=True):
            for product in scenario.products:
                first, second = st.columns(2)
                label = display_name(product.resource)
                products[product.resource] = (
                    first.text_input(f"{label} · priorité", str(product.weight), key=f"weight_{revision}_{product.resource}"),
                    second.text_input(f"{label} · minimum /min", str(product.minimum),
                                      key=f"minimum_{revision}_{product.resource}"),
                )
    return dict(budget=budget, initial={key: count for key, count in initial.items() if count or key in scenario.initial},
                machines=machines, supplies=supplies, transport=transport, products=products)


def recipes_table(scenario):
    def ingredients(quantities):
        return ", ".join(f"{number(value)} {display_name(key).lower()}" for key, value in quantities.items()) or "—"

    rows = []
    for recipe in scenario.recipes:
        efficiency = percent(recipe.efficiency * 100)
        if recipe.tier is not None:
            efficiency += f" → {percent(recipe.tier.efficiency * 100)} dès {number(recipe.tier.threshold)} cycles/min"
        rows.append({"Recette": display_name(recipe.id), "Machine": display_name(recipe.machine),
                     "Entrées par cycle": ingredients(recipe.inputs), "Sorties par cycle": ingredients(recipe.outputs),
                     "Cycles/min par machine": number(recipe.capacity), "Rendement": efficiency})
    with st.expander("Recettes et rendements"):
        table(rows)


def optimization(catalog):
    st.title("Optimisation")
    choose_scenario(catalog)
    state = st.session_state
    scenario = state.scenario
    recipes_table(scenario)
    with st.form(f"settings_{state.revision}"):
        settings = configuration(scenario, state.revision)
        st.caption("Les réglages sont appliqués au lancement des deux calculs.")
        submitted = st.form_submit_button("Optimiser la production", type="primary")
    if submitted:
        try:
            scenario = configure(scenario, **settings)
        except ValueError as error:
            st.error(f"Réglages invalides. {error}")
            return
        activate(state, scenario)
        with st.spinner("Calcul des deux affectations et vérification des flux…"):
            state.outcomes = evaluate(scenario)
        state.pop("sensitivity", None)
    if "outcomes" not in state:
        return
    initial, optimized = state.outcomes
    headline(scenario, initial, optimized)
    if optimized.report is not None and optimized.report.feasible:
        st.subheader("Réseau optimisé")
        show_network(scenario, optimized.result.configuration, sensitivity=state.get("sensitivity", ()))
        bottlenecks(scenario, optimized)
    if all(item.report is not None and item.report.feasible for item in (initial, optimized)):
        before_after(scenario, initial, optimized)
    verification(initial, optimized)


def headline(scenario, initial, optimized):
    st.subheader("Résultats")
    multi = len(scenario.products) > 1
    key = scenario.products[0].resource
    values = []
    for outcome in (initial, optimized):
        result = outcome.result
        values.append(result.objective if multi else (
            result.configuration.delivered[key] if result.configuration is not None else None
        ))
    before, after = values
    metric = "Score pondéré" if multi else f"{display_name(key)} /min"
    cols = st.columns(3)
    cols[0].metric(f"{metric} · initial", number(before))
    cols[1].metric(f"{metric} · optimisé", number(after))
    ratio = growth(before, after)[1] if before is not None and after is not None else None
    cols[2].metric("Évolution", percent(ratio))
    if before == 0 and after is not None:
        st.caption("Pourcentage indéfini avec un débit initial nul." if not multi else
                   "Pourcentage indéfini avec un score initial nul.")
    available = min(scenario.machine_budget, sum(machine.available for machine in scenario.machines))
    rows = []
    for title, outcome in (("Initiale", initial), ("Optimisée", optimized)):
        result = outcome.result
        used = sum(result.configuration.machines.values()) if result.configuration is not None else None
        rows.append({"Affectation": title, "Statut CP-SAT": STATUS[result.status],
                     "Machines utilisées / disponibles": f"{used} / {available}" if used is not None else "—",
                     "Calcul (s)": round(result.seconds, 3)})
    table(rows)
    for title, outcome in (("Affectation initiale", initial), ("Affectation optimisée", optimized)):
        if outcome.result.status == "infeasible":
            st.error(f"{title} · impossible avec ces contraintes.")
        elif outcome.result.status == "unknown":
            st.warning(f"{title} · aucune conclusion dans le temps imparti.")
    if multi:
        table([{"Produit": display_name(product.resource), "Initial /min": number(
                    initial.result.configuration.delivered[product.resource] if initial.result.configuration else None),
                "Optimisé /min": number(
                    optimized.result.configuration.delivered[product.resource] if optimized.result.configuration else None)}
               for product in scenario.products])


def bottlenecks(scenario, optimized):
    with st.expander("Goulots d’étranglement"):
        st.write("Un poste saturé utilise toute sa capacité. Un goulot est confirmé si augmenter une limite "
                 "améliore la production ou le score pondéré.")
        if optimized.result.status != "optimal":
            st.caption("Les essais de sensibilité nécessitent un optimum de référence.")
            return
        state = st.session_state
        if "sensitivity" not in state and st.button("Tester les limites"):
            trials = 2 + len(scenario.machines) + len(scenario.recipes) + 2 * len(scenario.resources)
            with st.spinner("Essai d’une hausse par limite…"):
                baseline, state.sensitivity = analyze_sensitivity(scenario, time_limit=min(10, 30 / trials))
            if baseline.status == "optimal":
                st.rerun()
        if "sensitivity" not in state:
            return
        if not state.sensitivity:
            st.warning("L’optimum de référence n’a pas été confirmé pendant ces essais.")
            return
        st.caption("Chaque limite est augmentée de 1 dans son unité. Des limites simultanées peuvent devoir être "
                   "relevées ensemble. Ajouter des machines ne suffit donc pas toujours.")
        unit = "du score pondéré" if len(scenario.products) > 1 else "du score"
        rows = []
        for trial in state.sensitivity:
            label = trial.constraint
            for prefix in ("disponibilité", "capacité de recette", "approvisionnement", "transport"):
                if label.startswith(prefix + " "):
                    label = f"{prefix.capitalize()} · {display_name(label[len(prefix) + 1:])}"
                    break
            rows.append({"Limite": label.capitalize() if " · " not in label else label,
                         f"Gain {unit}": number(trial.objective_gain),
                         "Diagnostic": "Goulot confirmé" if trial.limiting is True else (
                             "Aucun gain pour cette hausse" if trial.limiting is False else "Indéterminé"
                         )})
        table(rows)


def before_after(scenario, initial, optimized):
    st.subheader("Avant et après")
    if any(item.result.status == "feasible" for item in (initial, optimized)):
        st.caption("Écarts entre les meilleures solutions trouvées pendant les deux calculs.")
    products = comparison(scenario, initial.result, optimized.result)
    chart(px.bar([{"Produit": display_name(key), "Unités /min": float(value), "Affectation": label}
                  for key, old, new, _, _ in products for label, value in (("Initiale", old), ("Optimisée", new))],
                 x="Produit", y="Unités /min", color="Affectation", barmode="group",
                 color_discrete_sequence=COLORS), "production")
    if len(products) == 1:
        key, before, after, delta, ratio = products[0]
        if delta:
            sentence = f"{display_name(key)} : {number(before)} → {number(after)} unités/min"
            if ratio is not None:
                sentence += f" ({'+' if ratio > 0 else ''}{percent(ratio)})"
            sentence += "."
            if sum(initial.result.configuration.machines.values()) == sum(optimized.result.configuration.machines.values()):
                sentence += " Les deux affectations utilisent le même nombre de machines."
            st.write(sentence)
        else:
            st.write("Les deux affectations donnent le même débit.")
    else:
        delta, _ = growth(initial.result.objective, optimized.result.objective)
        st.write(f"Écart du score pondéré : {'+' if delta > 0 else ''}{number(delta)} point(s). "
                 "Le score combine les débits selon les priorités définies.")

    def usage(step):
        return percent(None if step.utilization is None else step.utilization * 100)

    rows = []
    for key, old in initial.report.steps.items():
        new = optimized.report.steps[key]
        rows.append({"Recette": display_name(key),
                     "Machines initiales": initial.result.configuration.machines[key],
                     "Machines optimisées": optimized.result.configuration.machines[key],
                     "Utilisation initiale": usage(old), "Utilisation optimisée": usage(new),
                     "Rendement initial / optimisé": f"{percent(old.efficiency * 100)} / {percent(new.efficiency * 100)}"})
    table(rows)


def verification(initial, optimized):
    st.subheader("Vérification indépendante")
    for title, outcome in (("Affectation initiale", initial), ("Affectation optimisée", optimized)):
        report = outcome.report
        if report is None:
            st.warning(f"{title} · aucune configuration à vérifier.")
        elif report.feasible:
            st.success(f"{title} · configuration réalisable, toutes les contraintes sont respectées.")
        else:
            for error in report.errors:
                st.error(f"{title} · {error}")
    st.caption("Le vérificateur contrôle la faisabilité. Le statut CP-SAT indique si l’optimalité a été prouvée.")
    reports = [(title, item.report) for title, item in (("Initiale", initial), ("Optimisée", optimized))
               if item.report is not None]
    if reports:
        with st.expander("Bilans de matières et contrôles"):
            st.write("Le vérificateur recalcule les flux et les rendements et contrôle les machines, "
                     "les approvisionnements, le transport et les minimums.")
            for name, report in reports:
                st.markdown(f"**Affectation {name.lower()}**")
                table(resource_rows(report))


def chart(figure, key):
    figure.update_layout(template="plotly_dark", paper_bgcolor="#101722", plot_bgcolor="#1a2433", height=265,
                         margin=dict(l=12, r=12, t=10, b=12), legend_title_text="")
    st.plotly_chart(figure, width="stretch", key=key)


def performances(_catalog):
    st.title("Performances")
    frame = pd.read_csv(BENCHMARK)
    columns = st.columns(3)
    columns[0].metric("Instances testées", len(frame))
    columns[1].metric("Optima prouvés", int(frame["status"].eq("optimal").sum()))
    columns[2].metric("Configurations vérifiées", int(frame["verification_seconds"].notna().sum()))
    grouped = frame.groupby("recipes", as_index=False).agg(
        instances=("seed", "size"), generation=("generation_seconds", "median"), solve=("solve_seconds", "median"),
        verification=("verification_seconds", "median"), optimal=("status", lambda values: values.eq("optimal").sum()),
    )
    labels = {"recipes": "Recettes", "instances": "Instances", "generation": "Génération médiane (ms)",
              "solve": "Résolution médiane (ms)", "verification": "Vérification médiane (ms)", "optimal": "Optima"}
    for key in ("generation", "solve", "verification"):
        grouped[key] = (grouped[key] * 1000).round(2)
    plot = px.line(grouped, x="recipes", y="solve", markers=True, labels=labels, color_discrete_sequence=COLORS)
    plot.update_xaxes(tickvals=grouped["recipes"].tolist())
    chart(plot, "medians")
    st.dataframe(grouped.rename(columns=labels), hide_index=True, width="stretch")
    st.caption("Trois graines (7, 18 et 42) par taille, un thread CP-SAT et deux secondes maximum par instance. "
               "Le tableau présente les médianes de results/benchmark.csv.")
