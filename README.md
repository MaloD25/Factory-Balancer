# Factory Balancer

Factory Balancer optimise l’affectation des machines dans un réseau de production acyclique. L’application Streamlit permet de configurer une usine, comparer deux affectations, inspecter les flux et mesurer les performances du moteur CP-SAT. Les cinq scénarios fournis utilisent des recettes fictives inspirées de Factorio.

## Installation et lancement

Depuis la racine du dépôt sous PowerShell. Le projet a été vérifié avec Python 3.15.0 et les versions de `requirements.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

Ouvrir l’URL locale affichée par Streamlit. Le graphe DOT est rendu dans le navigateur par Streamlit. L’exécutable système Graphviz est facultatif.

## Démonstration

1. Dans **Accueil**, choisir **Électronique simple** et lancer l’optimisation. Le réseau montre 1 four à fer, 3 fours à cuivre et 2 assembleurs, pour 60 circuits/min.
2. Dans **Simulation et vérification**, évaluer l’affectation manuelle proposée (2, 2, 2). Vérifier les bilans et choisir une durée pour extrapoler la production cumulée.
3. Dans **Comparaison**, lancer la comparaison. Le résultat passe de 40 à 60 circuits/min, soit +20 circuits/min et +50 %.
4. Dans **Configuration**, charger **Produits et ressources partagées**, puis comparer les livraisons et le score. Charger ensuite le scénario de transport et régler le transport de `solution` à 5/min. Après optimisation, **Tester les limites** confirme que relever cette capacité améliore l’objectif et marque la ressource en rouge.
5. Dans **Performances**, lancer le benchmark puis exporter le CSV. Le dépôt contient également le [relevé expérimental](results/benchmark.csv).

Les modifications de scénario doivent être validées avant de s’appliquer. Une modification validée invalide les affectations et rapports de l’ancien scénario. Le scénario actif peut être exporté puis réimporté en JSON.

## CLI et tests

```powershell
.\.venv\Scripts\python.exe -m src solve data/scenarios/01-electronique.json --initial
.\.venv\Scripts\python.exe -m src solve data/scenarios/05-transport.json --sensitivity
.\.venv\Scripts\python.exe -m src generate usine.json --recipes 12 --depth 4 --products 3 --seed 18
.\.venv\Scripts\python.exe -m src benchmark --sizes 5 10 20 50 100 --seeds 7 18 42 --time-limit 2 --output results/benchmark-local.csv
.\.venv\Scripts\python.exe -m pytest -q --basetemp=".venv/pytest-temp" -p no:cacheprovider
```

La commande `solve` retourne le statut réel, le temps CP-SAT en secondes, les flux et la vérification. Avec `--initial`, elle évalue aussi l’affectation initiale à machines fixes. Les fractions non entières sont sérialisées comme `"numérateur/dénominateur"`. Le benchmark exporte une ligne par paire taille/graine. Les champs relatifs à la solution restent vides quand aucune solution n’est disponible.

## Organisation

- `src/domain/` valide les scénarios, les DAG et les entrées/sorties JSON.
- `src/optimization/` formule le problème CP-SAT et calcule les diagnostics de sensibilité.
- `src/simulation/` recalcule et vérifie les flux indépendamment du solveur.
- `src/generation/` produit des réseaux en couches à partir d’une graine.
- `src/visualization/` prépare le graphe NetworkX pour l’affichage.
- `src/benchmark.py` mesure les instances et produit le CSV pour la CLI et Streamlit.
- `ui/` contient les six pages, leur état et les visualisations Graphviz et Plotly.
- `data/scenarios/` contient les exemples, `tests/` les tests et `results/` les mesures expérimentales.

Consulter le [modèle mathématique et technique](docs/modele.md) et la [trame de présentation et ses résultats](docs/presentation.md).
