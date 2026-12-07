"""Streamlit pages backed by the factory engine."""
from dataclasses import asdict, replace

import pandas as pd
import plotly.express as px
import streamlit as st

from src.benchmark import SEEDS, SIZES, benchmark, measurements_csv
from src.domain.models import Machine, Product, Recipe, Resource, Scenario
from src.domain.scenario_io import parse_scenario, scenario_json
from src.generation.generator import generate
from src.optimization.bottlenecks import analyze_sensitivity
from src.optimization.solver import solve
from ui.views import (
    STATUS, number, percent, resource_rows, result_metrics, result_status, show_network, step_rows, table,
)
from ui.workflow import TABLES, activate, comparison, edited_scenario, editor_rows, growth, inspect

COLORS = ["#80b7ff", "#ffab68", "#5ed7ad", "#bf9cf8", "#f77f91"]


def selected():
    return st.session_state.scenario


def open_scenario(scenario):
    activate(st.session_state, scenario)
    st.session_state.page = "Optimisation"


def home(catalog):
    with st.container(key="hero"):
        st.title("Factory Balancer")
        st.markdown("Optimisez les affectations de machines et suivez les flux de votre chaîne de production.")
        st.button("Analyser le scénario actif", type="primary", on_click=open_scenario, args=(selected(),))
    st.subheader("Scénarios de démonstration")
    with st.container(key="catalog"):
        columns = st.columns(2, gap="medium")
        for position, (key, scenario) in enumerate(catalog.items()):
            with columns[position % 2].container(border=True):
                st.markdown(f"#### {scenario.name}")
                count = len(scenario.recipes)
                st.caption(f"{count} {'recette' if count == 1 else 'recettes'} · {scenario.machine_budget} machines au maximum")
                st.write("Produits finaux · " + ", ".join(product.resource for product in scenario.products))
                st.button("Analyser", key=f"home_{key}", on_click=open_scenario, args=(scenario,))
    st.subheader("Comment fonctionne l’optimisation ?")
    st.write("CP-SAT cherche une affectation entière des machines et des débits qui maximisent les livraisons "
             "pondérées. Il tient compte des recettes, du transport et des approvisionnements. Un vérificateur "
             "recalcule ensuite les bilans de matière à partir de la configuration obtenue.")
    st.caption("Les cinq scénarios emploient des recettes fictives inspirées de Factorio.")


def apply_scenario(scenario):
    activate(st.session_state, scenario)
    st.session_state["notice"] = "Scénario chargé et validé."
    st.rerun()


def configuration(catalog):
    st.title("Configuration")
    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    scenario = selected()
    st.caption(f"Scénario actif · {scenario.name}")
    original, imported, generated = st.tabs(["Catalogue", "Importer", "Générer"])
    with original:
        options = list(catalog)
        choice = st.selectbox("Scénario prédéfini", options, format_func=lambda key: catalog[key].name)
        if st.button("Charger le scénario"):
            apply_scenario(catalog[choice])
        if st.button("Créer un nouveau scénario"):
            apply_scenario(Scenario("Nouvelle usine", 1, (Resource("matiere", 10), Resource("produit")),
                                    (Machine("machine", 1),),
                                    (Recipe("fabrication", "machine", 5, {"matiere": 1}, {"produit": 1}),),
                                    (Product("produit"),), {"fabrication": 1}))
    with imported:
        upload = st.file_uploader("Scénario JSON", type=["json"])
        if st.button("Valider et importer", disabled=upload is None):
            try:
                apply_scenario(parse_scenario(upload.getvalue()))
            except ValueError as error:
                st.error(f"Import impossible. {error}")
    with generated:
        with st.form("generator"):
            cols = st.columns(4)
            recipes = cols[0].number_input("Recettes", 1, 200, 8)
            depth = cols[1].number_input("Profondeur", 1, 30, 3)
            products = cols[2].number_input("Produits", 1, 100, 2)
            seed = cols[3].number_input("Graine", 0, 2147483647, 18)
            cols = st.columns(4)
            capacity_min = cols[0].number_input("Capacité min.", 1, value=5)
            capacity_max = cols[1].number_input("Capacité max.", 1, value=15)
            supply = cols[2].text_input("Matière première /min", "50")
            transport = cols[3].text_input("Transport /min (facultatif)")
            if st.form_submit_button("Générer une usine"):
                try:
                    apply_scenario(generate(recipe_count=recipes, depth=depth, product_count=products, seed=seed,
                                            capacity_range=(capacity_min, capacity_max), raw_supply=supply,
                                            transport=transport.strip() or None))
                except ValueError as error:
                    st.error(str(error))

    st.subheader("Paramètres du scénario")
    revision = st.session_state.revision
    with st.form(f"editor_{revision}"):
        first, second, third = st.columns([2, 1, 1])
        name = first.text_input("Nom de l’usine", scenario.name)
        budget = second.number_input("Budget de machines", min_value=0, value=scenario.machine_budget)
        scale = third.number_input("Échelle des activités", min_value=1, value=scenario.activity_scale,
                                   help="Subdivisions par cycle et par minute.")
        fictitious = st.checkbox("Recettes fictives", scenario.recipes_fictitious)
        st.caption('Utilisez des décimales ou des fractions (par ex. 3/4). Dans les recettes, entrez des objets JSON '
                   'comme {"fer": 1}. Une limite de transport vide signifie que le transport est illimité.')
        sections = st.tabs(["Ressources", "Machines", "Recettes et affectation initiale", "Produits finaux"])
        edited = {}
        for (section, headers), tab in zip(TABLES.items(), sections, strict=True):
            with tab:
                frame = pd.DataFrame(editor_rows(scenario, section), columns=list(headers), dtype="object")
                frame = st.data_editor(frame, num_rows="dynamic", hide_index=True, width="stretch",
                                       column_config={key: st.column_config.TextColumn(label) for key, label in headers.items()},
                                       key=f"edit_{section}_{revision}")
                edited[section] = frame.fillna("").to_dict("records")
        submitted = st.form_submit_button("Valider les modifications", type="primary")
    if submitted:
        try:
            draft = edited_scenario(name, budget, scale, fictitious, edited)
            if draft != scenario:
                apply_scenario(draft)
            st.info("Le scénario validé est identique au scénario actif.")
        except ValueError as error:
            st.error(f"Scénario invalide. {error}")
    st.download_button("Exporter le scénario JSON", scenario_json(scenario), "scenario.json", "application/json")


def resolve(scenario, *, time_limit, fixed=False):
    return inspect(scenario, solve(scenario, fixed_machines=fixed, time_limit=time_limit))


def optimization(_catalog):
    st.title("Optimisation")
    scenario = selected()
    st.caption(scenario.name)
    controls = st.columns([1, 2], vertical_alignment="bottom")
    time_limit = controls[0].number_input("Temps limite CP-SAT (s)", 0.1, 120.0, 10.0, step=0.5, key="solve_limit")
    with controls[1]:
        if st.button("Lancer l’optimisation", type="primary"):
            with st.spinner("CP-SAT cherche une affectation…"):
                st.session_state.optimized = resolve(scenario, time_limit=time_limit)
                st.session_state.pop("sensitivity", None)
    if "optimized" not in st.session_state:
        st.info("Lancez l’optimisation pour obtenir les débits, les affectations et le graphe du réseau.")
        return
    outcome = st.session_state.optimized
    result_metrics(outcome)
    if outcome.report is None:
        return
    if not outcome.report.feasible:
        st.error("Le vérificateur a détecté des incohérences.")
        for error in outcome.report.errors:
            st.write(error)
        return
    st.subheader("Capacités et flux")
    steps, flows = st.tabs(["Étapes de production", "Bilan par ressource"])
    with steps:
        table(step_rows(scenario, outcome))
    with flows:
        table(resource_rows(outcome.report))
    st.subheader("Goulots d’étranglement")
    st.caption("Un gain du score après hausse isolée d’une capacité confirme que cette limite affecte l’objectif. "
               "Un gain nul ne porte que sur la hausse testée.")
    if outcome.result.status == "optimal" and st.button("Tester les limites"):
        candidates = 2 + len(scenario.machines) + len(scenario.recipes) + 2 * len(scenario.resources)
        with st.spinner("Mesure du gain après chaque hausse de capacité…"):
            baseline, found = analyze_sensitivity(scenario, time_limit=min(time_limit, 30 / candidates))
            st.session_state.sensitivity = (baseline.status, found)
    baseline_status, confirmed = st.session_state.get("sensitivity", (None, ()))
    if baseline_status is not None and not confirmed:
        st.warning("Le calcul de sensibilité n’a pas prouvé l’optimum de référence dans le temps imparti.")
    if confirmed:
        rows = [{
            "Limite testée": row.constraint, "Hausse": number(row.increment),
            "Gain du score": number(row.objective_gain), "Statut de l’essai": STATUS[row.status],
            "Diagnostic": "Goulot confirmé" if row.limiting is True else (
                "Aucun gain pour cette hausse" if row.limiting is False else "Indéterminé"
            ),
        } for row in confirmed]
        table(rows)
    st.subheader("Réseau de production")
    show_network(scenario, outcome.result.configuration, key="optimized_graph", sensitivity=confirmed)


def simulation(_catalog):
    st.title("Simulation et vérification")
    scenario = selected()
    optimized, manual = st.tabs(["Configuration optimisée", "Affectation manuelle"])
    with optimized:
        if "optimized" in st.session_state:
            verification_panel(st.session_state.optimized, "optimized")
        else:
            st.info("Lancez l’optimisation pour vérifier la configuration obtenue.")
    with manual:
        revision = st.session_state.revision
        with st.form(f"manual_{revision}"):
            rows = [{"Recette": recipe.id, "Machines": scenario.initial.get(recipe.id, 0)} for recipe in scenario.recipes]
            frame = st.data_editor(pd.DataFrame(rows, columns=["Recette", "Machines"]), hide_index=True, width="stretch",
                                   disabled=["Recette"], column_config={
                                       "Machines": st.column_config.NumberColumn(min_value=0, step=1, required=True)
                                   }, key=f"manual_grid_{revision}")
            limit = st.number_input("Temps limite CP-SAT (s)", 0.1, 120.0, 10.0, step=0.5, key=f"manual_limit_{revision}")
            submitted = st.form_submit_button("Évaluer et vérifier", type="primary")
        if submitted:
            st.session_state.pop("manual", None)
            if frame["Machines"].isna().any() or any(value != int(value) for value in frame["Machines"].dropna()):
                st.error("Indiquez un nombre entier de machines pour chaque recette.")
            else:
                allocation = dict(zip(frame["Recette"], map(int, frame["Machines"]), strict=True))
                errors = scenario.allocation_errors(allocation)
                if errors:
                    st.error("\n\n".join(errors))
                else:
                    with st.spinner("Recherche des débits pour l’affectation fixée…"):
                        st.session_state.manual = resolve(replace(scenario, initial=allocation), time_limit=limit, fixed=True)
        if "manual" in st.session_state:
            verification_panel(st.session_state.manual, "manual")


def verification_panel(outcome, key):
    result_status(outcome.result)
    report = outcome.report
    if report is None:
        st.info("Aucune configuration de débit à vérifier pour ce calcul.")
        return
    if report.feasible:
        st.success("Configuration réalisable selon le vérificateur indépendant.")
    for error in report.errors:
        st.error(error)
    st.caption("Le contrôle de faisabilité recalcule les bilans à partir des activités et des coefficients des recettes.")
    checks = {
        "machines": "Affectations et disponibilités des machines", "capacity": "Capacités de production",
        "supply": "Approvisionnements", "transport": "Transport", "balance": "Bilans de matières",
        "delivery": "Débits finaux annoncés", "minimum": "Objectifs minimaux",
    }
    table([{"Contrôle": label, "Résultat": "Échec" if check in report.failed_checks
            else ("Conforme" if report.feasible else "Aucun écart relevé")}
           for check, label in checks.items()])
    tabs = st.tabs(["Bilans et livraisons", "Activités et rendements recalculés"])
    with tabs[0]:
        table(resource_rows(report))
    with tabs[1]:
        table(step_rows(selected(), outcome))
        table([{"Recette": key, "Ressource": resource, "Sortie nette /min": number(quantity)}
               for key, step in report.steps.items() for resource, quantity in step.outputs.items()])
    if not report.feasible:
        return
    st.subheader("Projection de production cumulée")
    duration = st.slider("Durée (minutes)", 1, 60, 15, key=f"projection_{key}")
    st.caption("Extrapolation du débit stable en régime permanent, sans stocks ni délai de démarrage.")
    data = [{"Minute": minute, "Produit": product, "Production cumulée": float(flow * minute)}
            for minute in range(duration + 1) for product, flow in outcome.result.configuration.delivered.items()]
    chart(px.line(data, x="Minute", y="Production cumulée", color="Produit", color_discrete_sequence=COLORS),
          f"projection_chart_{key}")


def chart(figure, key):
    figure.update_layout(template="plotly_dark", paper_bgcolor="#101722", plot_bgcolor="#1a2433",
                         margin=dict(l=12, r=12, t=25, b=12), legend_title_text="")
    st.plotly_chart(figure, width="stretch", key=key)


def compare(_catalog):
    st.title("Comparaison")
    scenario = selected()
    st.caption("Affectation initiale et optimisation libre sous les mêmes contraintes.")
    left, right = st.columns([1, 2], vertical_alignment="bottom")
    time_limit = left.number_input("Temps limite par résolution (s)", 0.1, 120.0, 10.0, step=0.5)
    with right:
        if st.button("Comparer les configurations", type="primary"):
            with st.spinner("Évaluation des configurations sous les mêmes contraintes…"):
                if "initial" not in st.session_state or st.session_state.initial.result.status not in {"optimal", "infeasible"}:
                    st.session_state.initial = resolve(scenario, time_limit=time_limit, fixed=True)
                if "optimized" not in st.session_state or st.session_state.optimized.result.status not in {"optimal", "infeasible"}:
                    st.session_state.optimized = resolve(scenario, time_limit=time_limit)
                    st.session_state.pop("sensitivity", None)
    if "initial" not in st.session_state:
        st.info("Lancez la comparaison pour évaluer aussi l’affectation initiale.")
        return
    initial, optimized = st.session_state.initial, st.session_state.optimized
    for heading, outcome, column in zip(("Initiale", "Optimisée"), (initial, optimized), st.columns(2), strict=True):
        with column:
            st.subheader(heading)
            result_status(outcome.result)
            st.metric("Machines affectées", sum(outcome.result.configuration.machines.values())
                      if outcome.result.configuration is not None else "—")
    if any(outcome.report is None or not outcome.report.feasible for outcome in (initial, optimized)):
        st.warning("Deux configurations vérifiées sont nécessaires pour calculer les écarts.")
        return
    if any(outcome.result.status == "feasible" for outcome in (initial, optimized)):
        st.caption("Les écarts portent sur les meilleures solutions trouvées pendant les calculs.")
    delta, ratio = growth(initial.result.objective, optimized.result.objective)
    before, after, change = st.columns(3)
    before.metric("Score pondéré initial", number(initial.result.objective))
    after.metric("Score pondéré optimisé", number(optimized.result.objective))
    change.metric("Écart du score pondéré", number(delta), percent(ratio) if ratio is not None else None,
                  delta_color="off" if delta == 0 else "normal")
    if ratio is None:
        st.caption("Le pourcentage d’évolution du score est indéfini lorsque le score initial est nul.")
    products = comparison(scenario, initial.result, optimized.result)
    table([{"Produit": key, "Initial /min": number(old), "Optimisé /min": number(new),
            "Écart /min": number(diff), "Écart relatif": percent(relative)}
           for key, old, new, diff, relative in products])
    chart(px.bar([{"Produit": key, "Débit /min": float(value), "Configuration": label}
                  for key, old, new, _, _ in products for label, value in (("Initiale", old), ("Optimisée", new))],
                 x="Produit", y="Débit /min", color="Configuration", barmode="group",
                 color_discrete_sequence=COLORS), "comparison_products")
    st.subheader("Machines, capacités et flux")
    steps = []
    for key, old in initial.report.steps.items():
        new = optimized.report.steps[key]
        steps.append({"Recette": key, "Machines initiales": initial.result.configuration.machines[key],
                      "Machines optimisées": optimized.result.configuration.machines[key],
                      "Activité initiale": number(old.activity), "Activité optimisée": number(new.activity),
                      "Utilisation initiale": percent(old.utilization * 100 if old.utilization is not None else None),
                      "Utilisation optimisée": percent(new.utilization * 100 if new.utilization is not None else None)})
    table(steps)
    with st.expander("Comparer les bilans par ressource"):
        for label, outcome in (("Initiale", initial), ("Optimisée", optimized)):
            st.markdown(f"**{label}**")
            table(resource_rows(outcome.report))
    st.subheader("Réseau avant et après")
    initial_tab, optimized_tab = st.tabs(["Initial", "Optimisé"])
    with initial_tab:
        show_network(scenario, initial.result.configuration, key="compare_initial")
    with optimized_tab:
        _, limits = st.session_state.get("sensitivity", (None, ()))
        show_network(scenario, optimized.result.configuration, key="compare_optimized", sensitivity=limits)


def performances(_catalog):
    st.title("Performances")
    st.write("Mesurez la génération du DAG, la résolution CP-SAT et la vérification indépendante.")
    with st.form("benchmark"):
        sizes = st.multiselect("Tailles (nombre de recettes)", SIZES, default=list(SIZES))
        seeds = st.multiselect("Graines", SEEDS, default=list(SEEDS))
        limit = st.number_input("Temps limite par instance (s)", 0.1, 10.0, 2.0, step=0.5)
        st.caption("Un seul thread de recherche CP-SAT par instance. Le plafond de résolution est "
                   "calculé par instance, hors génération et vérification.")
        run = st.form_submit_button("Lancer le benchmark", type="primary")
    if run:
        if not sizes or not seeds:
            st.warning("Sélectionnez au moins une taille et une graine.")
        else:
            progress = st.progress(0, text="Génération des instances…")
            measurements = []
            with st.spinner("Mesures en cours…"):
                for entry in benchmark(sorted(sizes), sorted(seeds), time_limit=limit):
                    measurements.append(entry)
                    progress.progress(len(measurements) / (len(sizes) * len(seeds)),
                                      text=f"{len(measurements)} instance(s) mesurée(s)")
            st.session_state.benchmark_results = measurements
    if "benchmark_results" not in st.session_state:
        return
    measurements = st.session_state.benchmark_results
    statuses = [entry.status for entry in measurements]
    metrics = st.columns(3)
    metrics[0].metric("Instances mesurées", len(measurements))
    metrics[1].metric("Optima prouvés", statuses.count("optimal"))
    metrics[2].metric("Configurations vérifiées", sum(entry.feasible is True for entry in measurements))
    frame = pd.DataFrame([asdict(entry) for entry in measurements])
    frame["Graine"] = frame["seed"].astype(str)
    frame["Statut"] = frame["status"].map(STATUS)
    timings = {"Résolution CP-SAT": "solve_seconds", "Génération": "generation_seconds",
               "Vérification indépendante": "verification_seconds"}
    timing = st.selectbox("Durée à visualiser", list(timings))
    metric = timings[timing]
    points = frame.dropna(subset=[metric])
    if points.empty:
        st.info("Aucune durée mesurée pour cette étape.")
    else:
        chart(px.scatter(points, x="recipes", y=metric, color="Graine", symbol="Statut",
                         labels={"recipes": "Recettes", metric: f"{timing} (s)"},
                         color_discrete_sequence=COLORS), "benchmark_timing")
    table([{"Recettes": entry.recipes, "Ressources": entry.resources, "Produits": entry.products,
            "Profondeur": entry.depth, "Graine": entry.seed, "Génération (ms)": round(entry.generation_seconds * 1000, 3),
            "Résolution (ms)": round(entry.solve_seconds * 1000, 3),
            "Vérification (ms)": round(entry.verification_seconds * 1000, 3) if entry.verification_seconds is not None else None,
            "Statut": STATUS[entry.status], "Score": number(entry.objective),
            "Configuration réalisable": "—" if entry.feasible is None else ("Oui" if entry.feasible else "Non"),
            "Limite (s)": entry.time_limit_seconds}
           for entry in measurements])
    st.download_button("Exporter les mesures CSV", measurements_csv(measurements), "benchmark.csv", "text/csv")
