# Trame de présentation · Factory Balancer

## Problème et résultat de référence

Répartir un nombre limité de machines pour maximiser la production d’un réseau de recettes. Avec une plaque de fer et trois plaques de cuivre par circuit, la configuration (2 fours à fer, 2 fours à cuivre, 2 assembleurs) est limitée à 120 / 3 = 40 circuits/min. La répartition (1, 3, 2) fournit 60 plaques de fer/min, 180 plaques de cuivre/min et 60 cycles d’assemblage/min. Elle livre 60 circuits/min, soit +50 % avec six machines.

Les recettes et les mesures de capacité des scénarios sont fictives. Factorio a inspiré la structure des chaînes.

## Méthode et architecture

- **Domaine** · DAG de recettes et de ressources. Les scénarios JSON donnent les coefficients, les limites et l’affectation initiale.
- **Optimisation** · CP-SAT choisit des nombres entiers de machines et des activités sur une grille. Les contraintes couvrent les capacités, le budget, les disponibilités par type, les bilans de matière, le transport et les minima de livraison. L’objectif maximise Σ wᵣdᵣ, puis minimise les machines à score égal. Les fractions sont converties exactement en entiers par des PPCM.
- **Pertes** · Le rendement réduit les sorties. Une variable booléenne et des contraintes conditionnelles sélectionnent le régime à partir du seuil inclus.
- **Générateur** · Réseau en couches reproduit par une graine. Le nombre de recettes, la profondeur et le nombre de produits définissent la taille.
- **Vérificateur** · Recalcul topologique des flux avec des fractions exactes. Il confirme la faisabilité. Le statut CP-SAT indique si l’optimalité a été prouvée.
- **Interface** · Accueil pour choisir, Optimisation pour régler et comparer, Performances pour consulter les mesures. Le graphe distingue l’orange des capacités saturées et le rouge des limites dont une hausse améliore l’objectif.

L’[explication pas à pas](explication-simple.md) développe l’exemple. Le [modèle mathématique](modele.md) détaille les variables et les contraintes.

## Résultats des scénarios

| Scénario | Livraison initiale /min | Livraison optimisée /min | Score initial → optimisé |
|---|---|---|---:|
| Électronique simple | 40 circuits | 60 circuits | 40 → 60 |
| Modules multicouches | 24 modules | 24 modules | 24 → 24 |
| Produits partagés | 20 boîtiers et 20 connecteurs | 25 boîtiers et 10 connecteurs | 80 → 85 |
| Rendements | 15 cristaux | 18,75 cristaux | 15 → 18,75 |
| Eau et transport | 6 unités de solution | 6 unités de solution | 6 → 6 |

Les dix résolutions ont donné un optimum prouvé et une configuration vérifiée. Le score multi-produit augmente malgré la baisse du débit de connecteurs, dont le minimum de 10/min est respecté.

## Résultats expérimentaux

Mesures enregistrées le 7 décembre 2026 sous Windows sur AMD Ryzen 5 7520U, avec Python 3.15.0 et OR-Tools 10.0.0. Trois graines (7, 18 et 42), un seul thread CP-SAT et un plafond de 2 s par instance. CP-SAT fournit son temps mural. La génération et la vérification sont chronométrées par `perf_counter`. Les valeurs ci-dessous résument les [15 mesures conservées](../results/benchmark.csv).

| Recettes | Génération médiane (ms) | CP-SAT médian (ms) | CP-SAT min–max (ms) | Vérification médiane (ms) | Optima prouvés et vérifiés |
|---:|---:|---:|---:|---:|---:|
| 5 | 0,31 | 3,56 | 2,48–6,22 | 0,33 | 3/3 |
| 10 | 0,43 | 9,87 | 4,98–11,33 | 0,48 | 3/3 |
| 20 | 0,75 | 34,97 | 8,73–39,28 | 0,80 | 3/3 |
| 50 | 1,72 | 99,68 | 74,17–392,71 | 1,78 | 3/3 |
| 100 | 5,89 | 278,68 | 241,15–533,09 | 3,73 | 3/3 |

La page **Performances** lit ce CSV. Les temps dépendent du matériel, de sa charge et de la difficulté des instances. Le benchmark CLI permet de reproduire le protocole avec un nouveau fichier de sortie.

## Démonstration en trois minutes

1. **0:00–0:25** · Ouvrir **Électronique simple** depuis l’accueil. Expliquer le ratio d’une plaque de fer pour trois plaques de cuivre.
2. **0:25–1:30** · Cliquer sur **Optimiser la production**. Montrer 40 → 60, les six machines sur le graphe et les bilans confirmés par le vérificateur.
3. **1:30–2:30** · Ouvrir **Produits et ressources partagées**, relancer et expliquer pourquoi le score pondéré passe de 80 à 85 même si un produit baisse. Le minimum des connecteurs est respecté.
4. **2:30–3:00** · Ouvrir **Performances**. Présenter les 15 optima vérifiés et les médianes de résolution.

## Limites à citer

Le régime est permanent. Le transport est agrégé par ressource et les activités suivent une grille. Un poste saturé n’est un goulot confirmé que si un relâchement testé améliore effectivement l’objectif. Plusieurs limites simultanées peuvent masquer le gain dans les essais individuels.
