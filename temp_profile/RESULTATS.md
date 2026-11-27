# Résultats expérimentaux

Généré automatiquement par `football_sma/experiments.py`.

## Comparaison des configurations

| Configuration | Épisodes | Buts | Tirs | xG moyen | Passes | Réussite passes | Possession Red % | Interceptions | Tackles | Pertes | Replans | Messages | Récompense |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BDI | 1 | 0.00 | 0.00 | 0.00 | 9.00 | 0.78 | 3.00 | 1.00 | 0.00 | 1.00 | 0.00 | 0.00 | 7.00 |
| BDI+PLAN | 1 | 0.00 | 0.00 | 0.00 | 5.00 | 0.80 | 2.00 | 1.00 | 0.00 | 1.00 | 9.00 | 0.00 | 4.00 |
| HYBRIDE | 1 | 0.00 | 0.00 | 0.00 | 5.00 | 0.80 | 2.00 | 1.00 | 0.00 | 1.00 | 9.00 | 3.00 | 4.00 |
| RÉACTIF | 1 | 0.00 | 0.00 | 0.00 | 35.00 | 0.97 | 55.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 36.00 |

## Lecture

- Les quatre configurations utilisent les mêmes graines d'évaluation.
- HYBRIDE est évalué après entraînement, avec `learning=False` et `epsilon=0`.
- Les valeurs sont des moyennes sur les épisodes ; voir `aggregate.csv` pour les écarts-types.
