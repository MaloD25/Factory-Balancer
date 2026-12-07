# Modèle mathématique et technique

## Hypothèses et données

Les flux sont des moyennes par minute en régime permanent. Chaque recette possède un type de machine, une capacité en cycles/min par machine et des coefficients d’entrée et de sortie en unités/cycle. Le réseau biparti orienté alterne les ressources et les recettes. Un tri topologique vérifie que le graphe est acyclique et ordonne les étapes du simulateur. Plusieurs recettes peuvent consommer ou produire la même ressource. L’approvisionnement extérieur peut compléter la production interne.

| Champ JSON | Signification |
|---|---|
| `name`, `recipes_fictitious` | Nom et indication du caractère fictif des recettes |
| `machine_budget` | Nombre total maximal de machines |
| `resources` | Identifiant `id`, limite extérieure `supply` (0 par défaut), limite facultative `transport` |
| `machines` | Identifiant `id` et nombre disponible `available` |
| `recipes` | `id`, type `machine`, `capacity`, dictionnaires `inputs` et `outputs`, rendement `efficiency` (1 par défaut), palier facultatif `tier` |
| `tier` | Seuil `threshold` en cycles/min et rendement `efficiency` à partir de ce seuil |
| `products` | `resource`, poids `weight` (1 par défaut), minimum `minimum` (0 par défaut) |
| `initial` | Nombre de machines par identifiant de recette. Une recette absente reçoit zéro machine lors de l’évaluation initiale |
| `activity_scale` | Nombre de subdivisions par cycle/min, 100 par défaut |

Les nombres hors effectifs et échelle acceptent les entiers, les décimales JSON et les chaînes de fractions, par exemple `"2/7"`. Les décimales JSON sont lues en base 10 exacte.

## Variables et contraintes

Pour chaque recette i, mᵢ est le nombre entier de machines affectées, xᵢ l’activité en cycles/min et cᵢ la capacité par machine. L’activité vérifie 0 ≤ xᵢ ≤ cᵢ mᵢ. La somme des mᵢ respecte le budget. La somme des mᵢ qui utilisent chaque type respecte sa disponibilité.

Pour chaque ressource r, qᵣ est le prélèvement extérieur, Cᵣ la consommation totale par les recettes, Pᵣ leur production nette et dᵣ la livraison finale. Pour une ressource absente de la liste des produits, dᵣ vaut zéro.

- qᵣ est compris entre zéro et la limite d’approvisionnement.
- Cᵣ est la somme des produits « coefficient d’entrée × activité ».
- Pᵣ est la somme des produits « coefficient de sortie × activité × rendement ».
- Cᵣ + dᵣ ≤ Pᵣ + qᵣ. La différence est un surplus évacué.
- Si une limite de transport Tᵣ existe, Cᵣ + dᵣ ≤ Tᵣ. C’est une capacité agrégée sur les quantités livrées aux recettes consommatrices et aux clients.
- Pour chaque produit, dᵣ est au moins égal au minimum demandé.

L’objectif principal maximise la somme des livraisons pondérées Σ wᵣ dᵣ. À objectif égal, le modèle minimise le nombre total de machines. Le score entier est multiplié par le budget plus un avant soustraction du nombre de machines. Un point de score supplémentaire domine ainsi toute variation du critère secondaire.

## Débits exacts dans CP-SAT

Si S est `activity_scale`, chaque activité est représentée par un entier nᵢ et vaut nᵢ/S. La limite machine est imposée par multiplication croisée. Cette grille borne la résolution des cycles, mais les quantités de matière peuvent avoir un pas différent.

Pour chaque ressource, on détermine le PPCM des dénominateurs des coefficients effectifs par subdivision de cycle et des limites applicables à cette ressource. Les termes du bilan sont tous multipliés par ce PPCM. Les prélèvements et livraisons ainsi représentés utilisent des entiers, et les coefficients, les pertes et les minimums restent exacts. Pour des activités fixées, les disponibilités résultantes et les bornes de livraison appartiennent à cette grille. L’objectif pondéré est à son tour converti en entier par un PPCM sur les coefficients de livraison. Les dénominateurs élevés peuvent dépasser la plage d’entiers CP-SAT et entraîner le rejet du modèle.

## Rendements

Un rendement constant multiplie toutes les sorties de la recette. Les entrées sont consommées entièrement. Le rendement décrit une réduction des quantités produites, sans modéliser de flux de déchets spécifique.

Le modèle accepte un palier par recette. L’activité totale d’une recette sélectionne le rendement bas sous le seuil et le rendement haut à partir du seuil inclus. Une variable booléenne sélectionne le régime. Des contraintes conditionnelles imposent le seuil et annulent l’activité de l’autre régime. Les sorties sont la somme des contributions de chaque régime, avec des coefficients constants. Pour un seuil t, le régime haut commence au premier entier nᵢ ≥ ⌈S × t⌉. L’exemple `04-rendements.json` combine un broyage à 80 % et un raffinage qui passe de 50 % à 75 % à 20 cycles/min.

## Vérification et diagnostic

Le vérificateur utilise les fractions Python, recalcule les productions à partir des activités et des recettes, et parcourt le DAG. Il contrôle les entrées disponibles à chaque étape, les affectations et les bilans, les pertes, les limites et les livraisons annoncées. Il accepte aussi les configurations saisies à la main.

```python
from src.domain.models import Configuration
from src.domain.scenario_io import load_scenario
from src.simulation.verifier import verify

scenario = load_scenario("data/scenarios/01-electronique.json")
configuration = Configuration(
    machines={"fonte_fer": 1, "fonte_cuivre": 3, "assemblage": 2},
    activity={"fonte_fer": 60, "fonte_cuivre": 180, "assemblage": 60},
    withdrawn={"minerai_fer": 60, "minerai_cuivre": 180},
    delivered={"circuits": 60},
)
report = verify(scenario, configuration)
assert report.feasible, report.errors
```

La vérification établit la faisabilité de cette configuration. Le statut d’optimalité provient de CP-SAT. Les statuts possibles sont `optimal`, `feasible` (solution trouvée), `infeasible` (impossibilité démontrée) et `unknown` (recherche indéterminée).

Pour chaque recette, le diagnostic fournit la capacité installée, l’activité, l’utilisation, la marge et les entrées dont le bilan ou le transport est saturé. L’utilisation est indéfinie si aucune machine n’est affectée. L’option `--sensitivity` résout de nouveau le problème après une hausse isolée d’une unité pour le budget, chaque disponibilité machine, chaque capacité de recette et les limites pertinentes d’approvisionnement ou de transport. Un gain positif au-delà du meilleur score de référence démontre qu’une hausse de cette limite améliore l’objectif. Un gain nul prouvé concerne seulement l’incrément testé. Des limites simultanées peuvent exiger plusieurs hausses combinées.

## Périmètre

Le modèle est statique. Il suppose des ressources partageables par type, un transport agrégé et un surplus évacuable. Les stocks, les délais de transport, le routage physique, la consommation d’énergie et les boucles de recyclage sont hors périmètre. L’optimum vaut pour la grille d’activité choisie. Une grille plus fine augmente la précision mais peut alourdir la résolution. Un calcul interrompu par la limite de temps peut rendre une solution réalisable ou un statut indéterminé.

Le générateur construit un réseau en couches avec au moins une recette par niveau intermédiaire et une recette par produit au dernier niveau. Il faut donc au moins `profondeur + produits − 1` recettes. À profondeur 1, le nombre de recettes est égal au nombre de produits. Les limites choisies peuvent contraindre le scénario généré jusqu’à un débit nul.
