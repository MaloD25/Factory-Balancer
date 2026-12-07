# Factory Balancer

Une usine dispose de machines qui transforment des matières premières en produits. Une mauvaise répartition des machines peut limiter sa production. Factory Balancer calcule une affectation qui maximise le débit, en tenant compte des recettes, du nombre de machines, des matières disponibles et des limites de transport.

## Fonctionnement

- **Accueil** présente les notions clés et les cinq scénarios fictifs.
- **Optimisation** permet de choisir ou de générer un scénario, de régler les limites de l’usine et de comparer l’affectation initiale à celle proposée par CP-SAT. Le graphe montre les flux et les capacités saturées. Le vérificateur indépendant recalcule les bilans. Le bouton **Tester les limites** mesure l’effet d’une hausse de chaque capacité.
- **Performances** présente les mesures enregistrées pour 5, 10, 20, 50 et 100 recettes.

Le moteur utilise Python, OR-Tools CP-SAT et NetworkX. L’interface utilise Streamlit, Graphviz et Plotly. Streamlit rend le graphe dans le navigateur sans installation de l’exécutable Graphviz.

## Installation et lancement

Depuis la racine du dépôt sous PowerShell. Le projet a été vérifié avec Python 3.15.0.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

Ouvrez l’adresse locale affichée par Streamlit. Pour commencer, ouvrez **Électronique simple** et cliquez sur **Optimiser la production**. Avec six machines, le débit passe de 40 à 60 circuits/min.

## Tests et ligne de commande

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp=".venv/pytest-temp" -p no:cacheprovider
.\.venv\Scripts\python.exe -m src solve data/scenarios/01-electronique.json --initial
.\.venv\Scripts\python.exe -m src generate usine.json --recipes 8 --depth 3 --products 2 --seed 18
.\.venv\Scripts\python.exe -m src benchmark --sizes 5 10 20 50 100 --seeds 7 18 42 --time-limit 2 --output results/benchmark-local.csv
```

Le moteur et la CLI se trouvent dans `src/`, les trois pages dans `ui/`, les scénarios dans `data/scenarios/` et les tests dans `tests/`. Consultez [l’explication pas à pas](docs/explication-simple.md), [le modèle mathématique](docs/modele.md) et [la trame de présentation](docs/presentation.md). Les mesures brutes figurent dans [le CSV de référence](results/benchmark.csv).
