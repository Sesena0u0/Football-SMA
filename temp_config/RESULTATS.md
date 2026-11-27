# Résultats expérimentaux

Généré automatiquement par `football_sma/experiments.py`.

## Comparaison des configurations

| Configuration | Épisodes | Buts | Tirs | xG moyen | Passes | Réussite passes | Possession Red % | Interceptions | Tackles | Pertes | Replans | Messages | Récompense |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BDI | 1 | 0.00 | 0.00 | 0.00 | 3.00 | 0.67 | 30.00 | 0.00 | 1.00 | 1.00 | 0.00 | 0.00 | -0.50 |
| BDI+PLAN | 1 | 0.00 | 0.00 | 0.00 | 1.00 | 1.00 | 90.00 | 0.00 | 0.00 | 0.00 | 1.00 | 0.00 | 3.00 |
| HYBRIDE | 1 | 0.00 | 0.00 | 0.00 | 1.00 | 1.00 | 90.00 | 0.00 | 0.00 | 0.00 | 1.00 | 2.00 | 3.00 |
| RÉACTIF | 1 | 0.00 | 0.00 | 0.00 | 3.00 | 0.67 | 32.00 | 1.00 | 1.00 | 2.00 | 0.00 | 0.00 | -4.50 |

## Lecture

- Les quatre configurations utilisent les mêmes graines d'évaluation.
- HYBRIDE est évalué après entraînement, avec `learning=False` et `epsilon=0`.
- Les valeurs sont des moyennes sur les épisodes ; voir `aggregate.csv` pour les écarts-types.
