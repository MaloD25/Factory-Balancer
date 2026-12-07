# Comprendre et présenter Factory Balancer

Les cinq scénarios utilisent des recettes fictives inspirées de Factorio. Les chiffres ci-dessous viennent du scénario électronique du projet.

## 1. Le problème concret

Une usine a six machines à répartir entre la fabrication de plaques de fer, la fabrication de plaques de cuivre et l’assemblage de circuits. Quel nombre de machines faut-il consacrer à chaque étape pour livrer le plus de circuits par minute ?

## 2. Les recettes et les ratios

Le scénario représente une plaque ou un circuit par cycle. Un four à fer fabrique jusqu’à 60 plaques de fer/min, un four à cuivre jusqu’à 60 plaques de cuivre/min et un assembleur jusqu’à 30 circuits/min. Un circuit consomme une plaque de fer et trois plaques de cuivre. Pour livrer 30 circuits/min, un assembleur à pleine capacité consomme donc 30 plaques de fer et 90 plaques de cuivre par minute.

## 3. Flux et capacités

Un flux est une quantité par minute. La capacité est la quantité maximale qu’un poste peut traiter ou qu’un transport peut acheminer. Avec deux machines de chaque type, l’usine dispose de 120 plaques de fer/min, 120 plaques de cuivre/min et 60 cycles d’assemblage/min. Ces capacités permettent respectivement de fabriquer 120, 40 et 60 circuits/min. La plus petite des trois bornes est 40. Pour atteindre ce débit, l’assembleur consomme 40 plaques de fer et 120 plaques de cuivre par minute.

Le poste cuivre est saturé dans cette affectation. Ajouter indépendamment une capacité dans une usine déjà réoptimisée peut avoir un effet différent, notamment si plusieurs limites bloquent le débit en même temps.

## 4. Le modèle mathématique exact

Le réseau alterne des ressources et des recettes. Les arcs entrants d’une recette portent les matières consommées, les arcs sortants les matières produites. Le graphe est acyclique. Le modèle représente un régime permanent.

Pour une ressource r, la consommation vaut Cᵣ = Σᵢ aᵢᵣxᵢ et la production nette Pᵣ = Σᵢ bᵢᵣηᵢxᵢ. Les coefficients aᵢᵣ et bᵢᵣ donnent les quantités d’entrée et de sortie par cycle, ηᵢ le rendement applicable, et xᵢ l’activité de la recette i en cycles/min. Voir le [modèle détaillé](modele.md).

## 5. Les variables de décision

Pour chaque recette i, le solveur choisit un nombre entier de machines mᵢ et une activité xᵢ = nᵢ/S, où nᵢ est entier et S vaut 100 par défaut. Par exemple, 40,01 cycles/min correspond à 4 001 subdivisions. Le solveur choisit aussi le prélèvement extérieur qᵣ et la livraison finale dᵣ pour les produits. L’évaluation de la configuration initiale fixe les nombres mᵢ et optimise les débits permis.

Les coefficients, les pertes et les bornes restent exacts. Pour chaque ressource, on multiplie le bilan par le plus petit commun multiple des dénominateurs nécessaires afin que CP-SAT puisse travailler avec des entiers.

## 6. La fonction objectif

L’objectif principal maximise la somme des livraisons pondérées Σᵣ wᵣdᵣ. Dans le scénario électronique, le poids du seul produit est 1. Pour deux produits, un boîtier de poids 3 contribue trois fois plus au score qu’un connecteur de poids 1. À score égal, le modèle préfère la solution qui affecte le moins de machines. Le score est converti en entier et multiplié par le budget plus un avant soustraction du nombre de machines, ce qui préserve la priorité du premier objectif.

## 7. Les contraintes

- L’activité d’une recette est comprise entre zéro et sa capacité par machine multipliée par le nombre de machines affectées.
- Le total affecté respecte le budget. Chaque type respecte aussi sa disponibilité.
- Le prélèvement extérieur ne dépasse pas la quantité disponible par minute.
- La consommation et la livraison d’une ressource respectent le bilan Cᵣ + dᵣ ≤ Pᵣ + qᵣ. Le surplus peut être évacué.
- Si une limite de transport est fixée, Cᵣ + dᵣ reste sous cette limite.
- Chaque produit respecte son minimum de livraison. Les ressources qui ne sont pas des produits finaux ont une livraison nulle.

## 8. Comment CP-SAT trouve et prouve le résultat

CP-SAT utilise les contraintes pour réduire les possibilités, explore des affectations et compare leurs scores aux bornes qu’il calcule. Quand aucune affectation restante ne peut améliorer le résultat trouvé, il prouve l’optimum. Si le temps s’écoule avant la preuve, il peut retourner une solution réalisable ou un statut indéterminé. Il peut aussi démontrer que les contraintes sont incompatibles.

Dans l’exemple, un four à fer fournit 60 plaques/min, trois fours à cuivre 180 plaques/min et deux assembleurs 60 circuits/min. À 60 circuits/min, les trois capacités correspondent exactement aux besoins. Au-delà de 60, il faudrait au moins deux fours à fer, quatre fours à cuivre et trois assembleurs, soit neuf machines. Le budget de six interdit ce dépassement.

## 9. Pertes et rendements par paliers

Un rendement de 80 % signifie que 10 unités nominales en sortie donnent 8 unités utilisables. Les entrées prévues par la recette sont consommées entièrement. Dans le quatrième scénario, le raffinage utilise un rendement de 50 % sous 20 cycles/min et de 75 % dès 20 cycles/min. Le régime est déterminé par l’activité totale de la recette. Une variable booléenne sélectionne le régime et des contraintes conditionnelles imposent le seuil et annulent la variable d’activité du régime inactif. On obtient une formulation avec des coefficients constants dans chaque régime.

## 10. Le générateur d’usines

Le générateur construit des couches successives de recettes. Chaque couche transforme les ressources de la précédente et la dernière produit les produits finaux. La même graine et les mêmes paramètres reproduisent le même réseau. L’interface propose la taille, le nombre de produits et la graine. Elle choisit une profondeur allant jusqu’à trois étapes et fixe un approvisionnement proportionnel au nombre de recettes. La ligne de commande permet de régler ces choix.

## 11. Le vérificateur indépendant

À partir du scénario et des activités choisies, le vérificateur parcourt le DAG et refait les bilans en fractions exactes. Il contrôle les nombres de machines, les capacités, les entrées, les sorties corrigées par le rendement, le transport et les objectifs minimaux. Il peut confirmer que le débit annoncé est réalisable. La preuve que ce débit est le meilleur vient du statut CP-SAT.

## 12. Les résultats

| Scénario | Initial | Optimisé |
|---|---:|---:|
| Électronique simple | 40 circuits/min | 60 circuits/min (+50 %) |
| Modules multicouches | 24 modules/min | 24 modules/min |
| Produits partagés | 20 boîtiers et 20 connecteurs/min | 25 boîtiers et 10 connecteurs/min |
| Rendements | 15 cristaux/min | 18,75 cristaux/min |
| Eau et transport | 6 unités/min | 6 unités/min |

Dans le multi-produit, le score passe de 80 à 85 avec les poids 3 et 1. Les 15 instances de benchmark ont donné des optima prouvés et des configurations vérifiées. Les mesures de temps sont dans [le CSV](../results/benchmark.csv).

## 13. Les limites

Le modèle utilise des débits stables et un transport agrégé par ressource. Il laisse de côté les stocks, les délais de démarrage, le routage physique et les boucles de recyclage. L’optimum dépend de la grille des activités. Le test des goulots relève chaque limite d’une unité et peut manquer un gain qui exige de relever plusieurs limites ensemble. Dans le scénario Eau et transport, produire plus de 6 unités/min nécessiterait à la fois davantage d’eau et un débit de transport plus élevé.
