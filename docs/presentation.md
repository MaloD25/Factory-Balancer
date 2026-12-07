# Factory Balancer · support de présentation

## Problématique et objectifs

Dans une chaîne de production, la cadence d’un produit final dépend des ratios de fabrication, de la distribution des machines et de contraintes partagées comme l’approvisionnement et le transport. Le projet recherche l’affectation entière qui maximise les livraisons pondérées, puis contrôle la faisabilité de cette affectation par un calcul indépendant. L’interface rend visibles les compromis, les consommations et les capacités qui limitent effectivement la production.

Les cinq scénarios du catalogue et les scénarios générés ont des **recettes fictives**. Factorio a inspiré la structure des chaînes. Les débits et coefficients présentés sont ceux du projet.

## Architecture implémentée

| Composant | Rôle |
|---|---|
| Domaine et JSON | Modèles typés, fractions exactes, validation des références, des effectifs et du DAG |
| Optimisation | Construction du modèle OR-Tools CP-SAT, résolution et diagnostics par perturbation |
| Simulation et vérification | Parcours topologique, calcul des entrées/sorties et contrôle des bilans et limites |
| Génération | Construction de DAG en couches à partir de paramètres et d’une graine |
| Visualisation | Graphe NetworkX annoté rendu en DOT par Streamlit, comparaisons et projections Plotly |
| Interface et CLI | Six pages Streamlit et commandes `solve`, `generate`, `benchmark` sur le même moteur |
| Benchmark | Mesures par instance, graine et limite de temps, avec export CSV |

L’interface garde le scénario et les calculs en session. Valider un scénario différent invalide les résultats liés à l’ancien scénario. Le moteur garde les mêmes conventions de la CLI historique.

## Formulation

Pour chaque recette i, mᵢ est le nombre entier de machines, nᵢ le nombre entier de subdivisions d’activité et xᵢ = nᵢ/S l’activité en cycles/min. S vaut 100 par défaut. Avec cᵢ la capacité d’une machine, les contraintes sont xᵢ ≤ cᵢmᵢ, Σ mᵢ ≤ budget, et pour chaque type de machine Σ mᵢ du type ≤ disponibilité. En configuration initiale ou manuelle, les mᵢ sont fixés.

Pour chaque ressource r, qᵣ est le prélèvement externe et dᵣ la livraison client. On pose Cᵣ = Σ aᵢᵣxᵢ et Pᵣ = Σ bᵢᵣηᵢxᵢ, avec aᵢᵣ le coefficient d’entrée, bᵢᵣ celui de sortie et ηᵢ le rendement applicable. Les contraintes imposent :

- 0 ≤ qᵣ ≤ approvisionnement disponible.
- Cᵣ + dᵣ ≤ Pᵣ + qᵣ, avec possibilité d’évacuer un surplus.
- Cᵣ + dᵣ ≤ capacité de transport si elle est renseignée.
- dᵣ ≥ minimum pour chaque produit final. dᵣ = 0 pour les autres ressources.

L’objectif principal maximise Σ wᵣdᵣ. À score égal, le solveur minimise Σ mᵢ. Un PPCM par ressource convertit les coefficients et les limites en entiers exacts. Un autre PPCM convertit l’objectif pondéré en score entier. CP-SAT maximise ce score multiplié par le budget plus un, puis diminué du nombre de machines. Le statut optimal est relatif à cette grille d’activité.

### Rendements par paliers

Les sorties sont multipliées par un rendement constant ou par le rendement du régime sélectionné. Une variable booléenne active le régime haut à partir de nᵢ ≥ ⌈S × seuil⌉, seuil inclus. L’activité est partagée entre deux variables, l’une par régime, et des contraintes conditionnelles annulent l’activité du régime inactif. Les sorties sont donc exprimées avec des coefficients constants. Dans le scénario de rendement, le broyage vaut 80 % et le raffinage passe de 50 % à 75 % à 20 cycles/min.

### Vérification indépendante

Le simulateur parcourt le DAG en ordre topologique et recalcule les consommations et sorties nettes à partir des activités, des coefficients et des rendements. Il contrôle les effectifs, la grille d’activité, les capacités, les prélèvements, le transport, les bilans, les livraisons et les minima. Les écarts sont signalés par contrôle. Une vérification réussie démontre la faisabilité du plan. Seul le statut du solveur établit ici l’optimalité. La projection temporelle multiplie le débit stable par la durée et relève du régime permanent.

### Goulots

Une recette saturée utilise toute la capacité des machines affectées. Pour établir une limite de l’objectif, on augmente une borne d’une unité et on résout de nouveau. Un gain positif au-delà de l’optimum de référence confirme l’effet de ce relâchement. Dans le scénario eau et transport, l’eau disponible (12/min pour une consommation de 2 unités par cycle) et le transport de solution (6/min) plafonnent tous deux le débit à 6/min. Relever l’une des limites seule laisse l’autre plafonner le résultat.

### Générateur

Le générateur constitue des couches de recettes. Chaque couche consomme des ressources de la précédente et la dernière couche produit les sorties finales. Chaque sortie d’une couche intermédiaire alimente au moins une recette suivante. Les capacités et les coefficients sont tirés à partir d’un générateur pseudo-aléatoire initialisé avec la graine demandée. La profondeur compte les étages de recettes, soit la moitié de la longueur d’un chemin maximal du graphe biparti.

## Résultats des scénarios prédéfinis

| Scénario | Livraison initiale /min | Livraison optimisée /min | Score initial → optimisé |
|---|---|---|---:|
| Électronique simple | 40 circuits | 60 circuits | 40 → 60 |
| Modules multicouches | 24 modules | 24 modules | 24 → 24 |
| Produits partagés | 20 boîtiers et 20 connecteurs | 25 boîtiers et 10 connecteurs | 80 → 85 |
| Rendements | 15 cristaux | 18,75 cristaux | 15 → 18,75 |
| Transport et approvisionnement | 6 unités de solution | 6 unités de solution | 6 → 6 |

Les dix résolutions, initiales et optimisées, ont renvoyé un optimum prouvé et passé la vérification. Pour l’électronique, l’affectation passe de (2, 2, 2) à (1, 3, 2) pour le fer, le cuivre et l’assemblage. Dans le scénario multi-produit, un boîtier pèse trois points et un connecteur un point. Le score augmente de 6,25 % malgré la baisse du débit de connecteurs, dont le minimum de 10/min est respecté.

## Résultats expérimentaux

Mesures du 7 décembre 2026 sous Windows sur AMD Ryzen 5 7520U, avec Python 3.15.0 et OR-Tools 10.0.0. Les graines 7, 18 et 42 sont utilisées pour chaque taille et pour la recherche CP-SAT, avec un seul worker et une limite de 2 s par instance. CP-SAT fournit son temps mural de résolution. La génération et la vérification sont chronométrées par `perf_counter`. Les valeurs ci-dessous résument les [15 lignes mesurées](../results/benchmark.csv).

| Recettes | Ressources | Produits | Profondeur | Génération médiane (ms) | CP-SAT médian (ms) | CP-SAT min–max (ms) | Vérification médiane (ms) | Optima prouvés et vérifiés |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 6 | 1 | 5 | 0,31 | 3,56 | 2,48–6,22 | 0,33 | 3/3 |
| 10 | 11 | 3 | 5 | 0,43 | 9,87 | 4,98–11,33 | 0,48 | 3/3 |
| 20 | 21 | 3 | 5 | 0,75 | 34,97 | 8,73–39,28 | 0,80 | 3/3 |
| 50 | 51 | 3 | 5 | 1,72 | 99,68 | 74,17–392,71 | 1,78 | 3/3 |
| 100 | 101 | 3 | 5 | 5,89 | 278,68 | 241,15–533,09 | 3,73 | 3/3 |

Aucun temps limite n’a empêché la preuve d’optimalité sur ces 15 instances. Les scores exacts par instance figurent dans le CSV. Les instances ont des recettes, capacités et liaisons différentes selon la graine. Les temps mesurés dépendent du matériel et de sa charge. Ces mesures décrivent les instances produites par ce générateur et ne caractérisent pas le pire cas de CP-SAT. Pour reproduire le protocole et conserver le relevé original :

```powershell
.\.venv\Scripts\python.exe -m src benchmark --sizes 5 10 20 50 100 --seeds 7 18 42 --time-limit 2 --output results/benchmark-local.csv
```

## Limites et perspectives

Le modèle est statique et acyclique. Il utilise un transport agrégé par ressource, une grille d’activité finie et un palier par recette. La sensibilité teste les relâchements un par un et peut manquer les gains qui demandent de lever plusieurs contraintes ensemble. Le générateur produit des DAG en couches, avec un profil de difficulté qui dépend des paramètres et de la graine.

Des extensions possibles sont le routage explicite sur un réseau de convoyeurs, des mesures sur des topologies plus variées, l’analyse de relâchements combinés et une simulation événementielle avec stocks et délais.
