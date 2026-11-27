# Assets optionnels

Le rendu fonctionne sans aucun asset (rectangles et cercles). Pour une image de
gardien en plongeon :

- placez `assets/gk_dive.png` (idéalement un PNG transparent, 18 × 44 ou plus
  grand, dessiné dans le sens du plongeon « vers le bas ») ;
- `viewer.py` la charge automatiquement et utilise
  `pygame.transform.flip(image, gk_dive_dir < 0, False)` pour le plongeon dans
  l'autre sens : une seule image suffit.

Le rectangle de secours est allongé **latéralement** (18 × 44), pas vers l'avant.
