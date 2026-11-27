# Plan de réalisation — Football multi-agent (M2 SMA)

> Document de pilotage du projet. Il suit l'avancement réel et sert de carte du code.
> Le sujet détaillé est dans [`SUJET.md`](SUJET.md).

## 1. Décisions de conception

| Sujet | Décision |
|---|---|
| Plateforme | Mesa 3.3.1 (`ContinuousSpace`) + pygame 2.6 pour le rendu |
| Terrain | 800 × 500, deux buts de 160 de large, espace continu |
| Équipes | 5 joueurs : `GK, DEF, DEF, MID, FWD` ; formation par rôle |
| Ballon | attaché au porteur ; physique (vitesse + friction) uniquement pendant passe/tir |
| Simulation | pas de temps fixe (1 tick = 1 action), découplé du rendu |
| Déterminisme | `random.Random(seed)` conservé dans le modèle (`model.prng`) |
| Modes | `reactive`, `bdi`, `bdi_plan`, `hybride` — un seul code, des drapeaux |
| Rendu | `viewer.py` séparé ; mode headless pour les expériences |
| Apprentissage | Q-learning tabulaire, uniquement pour le porteur (PASS/DRIBBLE/SHOOT) |
| Expériences | mêmes graines pour les 4 configs, ≥ 30 épisodes d'évaluation |
| Explicabilité | trace JSONL par décision (croyances, désirs, intention, plan, Q, raison) |

## 2. Architecture cible

```
football_sma/
  config.py        constantes + SimConfig (modes, récompenses, formation)
  model.py         SoccerModel : espace, possession, buts, score, bus, métriques
  ball.py          Ballon (owner, vol, capture)
  agents.py        PlayerAgent : orchestrateur hybride + actions
  behaviours.py    FSM TP0, couche réactive (subsomption), règles de production
  beliefs.py       Belief + BeliefBase + révision (source/confiance/récence)
  planning.py      ActionSchema, état symbolique, BFS, plans multi-agents, conflits
  messages.py      Message, performatifs, bus de messages
  learning.py      QLearner + export/import
  metrics.py       résumé d'épisode + export CSV/JSONL
  experiments.py   4 configs × seeds, entraînement/évaluation, graphiques
  viewer.py        rendu pygame + HUD + contrôles
  main.py          CLI : démo live / expériences
main.py            lanceur racine -> football_sma.main
tests/             tests par TP + modèle + smoke expériences
docs/              SUJET.md, PLAN.md, ARCHITECTURE.md, RAPPORT.md
results/           CSV, JSON, graphiques, q_hybrid.json (généré)
```

Flux d'un tick :

```
bus.deliver()
pour chaque joueur (ordre mélangé) :
    révision croyances <- perception
    messages entrants
    couche réactive (urgence)  --priorité--> action
    sinon BDI (désirs -> intention) -> plan -> action
    sinon règles de production / FSM
    hybrid : Q-learning choisit parmi PASS/DRIBBLE/SHOOT si porteur
    exécution (déplacement, passe, tir)
résolution des chevauchements
physique du ballon, capture, but
métriques + trace
```

## 3. Jalons et état

Légende : `[ ]` à faire · `[~]` en cours · `[x]` fait et testé

### J0 — Documentation et socle
- [x] Lire le PDF et rédiger `docs/SUJET.md`
- [x] Rédiger `docs/PLAN.md`
- [x] `config.py` + arborescence du package
- [x] `README.md`, `requirements.txt`, `.gitignore`
- [x] sauvegarde de l'ancien code puis suppression des anciens fichiers plats

### J1 — TP0 : modèle + agent réactif
- [x] `Ball` avec propriétaire, passe, tir, capture
- [x] `SoccerModel` : formation, buts, score, remise en jeu, seed, tick
- [x] FSM CHASE / ATTACK / SUPPORT / DEFEND
- [x] actions de base (move, dribble, pass, shoot)
- [x] journal d'explicabilité minimal
- [x] tests TP0 (4 tests du sujet) + but + déterminisme

### J2 — TP1 : architecture explicite
- [x] `behaviours.py` : module réactif, subsomption 4 niveaux
- [x] règles de production + priorités + résolution de conflit
- [x] trace « module actif » (règle / réactif / BDI / plan / Q)
- [x] tests TP1 (inhibition, conflit de règles)
- [x] diagramme d'architecture (`docs/ARCHITECTURE.md`)

### J3 — TP2 : BDI
- [x] `beliefs.py` : Belief, BeliefBase, révision confiance/récence
- [x] croyances environnementales / relationnelles / sociales / personnelles
- [x] génération de désirs + utilités
- [x] sélection et maintien d'intention (engagement simple)
- [x] abandon si impossible / satisfaction si accomplie
- [x] tests TP2 (révision, désir non retenu, intention abandonnée)

### J4 — TP3 : planification
- [x] `planning.py` : ActionSchema, BFS, buts symboliques
- [x] exécution de plan + replan si précondition invalidée
- [x] plan multi-agent (`PlannedAction`) + détection de conflits
- [x] tests TP3 (plan valide, but final, replan, conflits)
- [x] scénario C (plan devenu impossible)

### J5 — TP4 : communication
- [x] `messages.py` : Message, bus, livraison au tick suivant
- [x] INFORM / REQUEST / PROPOSE / CONFIRM
- [x] protocole REQUEST → CONFIRM → passe ; INFORM invalide le plan
- [x] tests TP4 (croyance modifiée, requête refusée, engagement, invalidation)
- [x] scénario B (information contradictoire)

### J6 — TP5 : apprentissage
- [x] `learning.py` : QLearner, choix ε-glouton, mise à jour
- [x] discrétisation d'état `(zone, pression, possession, coéquipier libre)`
- [x] récompenses du sujet + crédit des événements
- [x] ε = 0 / 0.2 / décroissant + export des métriques
- [x] tests TP5 (Q change, exploration, distribution, évaluation séparée)
- [x] scénario D (mauvais raccourci)

### J7 — TP6 : hybride + expériences
- [x] arbitrage réactif > BDI > plan > communication > Q
- [x] 4 configurations via `SimConfig.mode`
- [x] `experiments.py` : 30 seeds, train/eval, CSV, graphiques
- [x] scénario A (pression sur le porteur)
- [x] tableau comparatif + `results/RESULTATS.md`

### J8 — Rapport et démo
- [x] `docs/RAPPORT.md` rédigé et rempli avec les résultats du run 30 épisodes
- [x] traces d'exécution (révision, intention, replan, Q)
- [x] README final + commandes de démonstration
- [x] vérification grille d'évaluation (20 pts)
- [ ] relecture/ajustement final du rapport et de la démonstration orale

### J9 — Couche tactique « jeu de football »
- [x] `tactics.py` : xG approximatif, angle, défenseurs dans le cône, gardien
- [x] évaluation de **chaque** option de passe (ligne, ouverture, progression, danger)
- [x] choix de la cible de passe (plus seulement « PASS »)
- [x] seuils de tir / passe pour éviter les tirs dans un mur et les passes suicidaires
- [x] pressing, marquage côté but, soutien par rôle et largeur/profondeur
- [x] duels/tacles : un adversaire proche peut récupérer le ballon
- [x] état Q enrichi (ligne ouverte, qualité de tir, défenseurs proches)
- [x] métriques xG, passes clés, tirs ratés, tackles
- [x] tests tactiques (`tests/test_tactics.py`) : 137 tests verts

### J10 — Discipline de poste
- [x] `tactics.role_position` : zone par rôle (GK/DEF/MID/FWD) et par phase
- [x] limites : défenseur ≤ 46 % en attaque, ≤ 32 % en défense ; attaquant ≥ 40 %
- [x] un seul chasseur (deux dans le tiers défensif) via `chaser_ids`
- [x] les non-chasseurs utilisent `MAINTAIN_SHAPE` / `HOLD_SHAPE`
- [x] pressing réservé au joueur le plus proche, les autres marquent/tiennent
- [x] tests `tests/test_roles.py` : 137 tests verts

### J11 — Configuration JSON
- [x] `SimConfig.from_json` / `from_dict` : terrain, ballon, duels, tactique, simulation
- [x] `teams.Red` / `teams.Blue` : nombre, rôle, position, vitesse par joueur
- [x] coordonnées `own_goal`, `field` ou `absolute`
- [x] vitesses de passe/tir, friction, multiplicateurs globaux
- [x] `python main.py --config ...` et `--config` pour les expériences
- [x] exemples `config/default_5v5.json`, `rapide_5v5.json`, `lent_5v5.json`, `3v3.json`
- [x] tests `tests/test_config_json.py` (137 tests verts)

### J12 — Attributs, gardien et variété
- [x] `attributes.py` : physique, technique, mental, défense, gardien (0–100)
- [x] vitesse de passe/tir calculée par `strength`/`technique`/`shot_power` (plus de constante globale)
- [x] physique du ballon : masse, friction, drag, rebond, vitesse maximale
- [x] passes typées : courte, longue, en profondeur, en retrait, latérale, centre
- [x] réception intelligente : le receveur court vers le point de passe
- [x] gardien : position, sortie, prise à la main, plongeon, parade, relevé
- [x] plongeon latéral (rectangle vertical), vitesse ~1,25×, direction verrouillée
- [x] relevé long (~30 ticks) et impossible de bouger pendant la récupération
- [x] parade selon le point de contact ; capture prioritaire sur balle facile
- [x] flottement de poste (`roam_offset`) pour éviter les joueurs robots
- [x] anti-répétition : cibles récentes pénalisées, urgence offensive, patterns
- [x] rendu du gardien avec rectangle et support `assets/gk_dive.png` + flip
- [x] `default_5v5.json` devient la version lente ; `rapide_5v5.json` conservé

### J13 — Ballon libre, inertie et dribbles
- [x] `movement.py` : accélération, décélération, rotation limitée, inertie
- [x] ballon non collé : touches de pied, `dribble_reach`, `touch_cooldown`
- [x] contrôle du ballon : `first_touch`, `composure`, vitesse, échec de contrôle
- [x] perte de contrôle si le ballon est trop loin
- [x] passes à ligne coupée rejetées ; passes en retrait/latérales
- [x] dribbles dans 8 directions et feintes (`CUT_LEFT`, `CUT_RIGHT`, `LEFT`, `RIGHT`)
- [x] duels avec inertie et ballon libre
- [x] tests `test_movement.py`, `test_free_ball.py`, `test_decisions.py` (137 tests verts)

### J14 — Terrain 11v11 et caméras
- [x] `config/11v11_grand.json` : 1600 × 900, 11 joueurs par équipe, 4-4-2
- [x] fenêtre adaptée à l'écran (le terrain ne dépasse plus)
- [x] caméra `follow` avec lerp sur le ballon
- [x] caméra `full` pour voir tout le terrain
- [x] touche `C` pour basculer, `+`/`-` pour le zoom
- [x] buts visibles même en vue complète (marge autour du terrain)
- [x] tests de chargement 11v11 (137 tests verts)

### J14 bis — Performance 11v11
- [x] cache tactique par joueur et par tick (`shot`, `pass`, `dribble`)
- [x] options de passe/dribble/tir calculées uniquement pour le porteur
- [x] cache par équipe de `pressing_player` et `chaser_ids`
- [x] `rl_state` et `plan_for` allégés pour les joueurs sans ballon
- [x] 5v5 : ~2,5 ms/tick ; 11v11 : ~7 ms/tick (contre ~29 ms avant)
- [x] 11v11 : 60 FPS possible ; 1000 ticks en ~5,7 s au lieu de ~70 s

### J15 — Habillage pixel art
- [x] `football_sma/sprites.py` : chargement des feuilles 16×16 et des JSON
- [x] fond `ol0` retiré par flood-fill (les zones sombres internes restent)
- [x] maillot rouge par échange de palette (`kb*` → `ka*`)
- [x] gardien jaune / bleu, plongeon, arrêt et célébration
- [x] ballon animé selon la distance parcourue
- [x] terrain dessiné inchangé, repli vectoriel si les assets manquent
- [x] tests `tests/test_sprites.py` (137 tests verts)

### J16 — Filet dynamique
- [x] le ballon franchit la ligne, garde sa vitesse et entre dans le filet
- [x] collisions du filet (fond et côtés) au lieu d'une téléportation au centre
- [x] profondeur de but proportionnelle à la largeur (`goal_depth`)
- [x] pause de 90 ticks (~1,5 s) avant la remise en jeu, réglable (`goal_pause_ticks`)
- [x] filet dessiné en mailles et déformé autour du ballon (`net_impulse`, `net_phase`)
- [x] la ligne de but hors du cadre reste une collision (le ballon rebondit)
- [x] tests `test_model.py` (filet, remise en jeu) et `test_sprites.py` (rendu)

### J17 — Bancs de touche et entraîneurs (mode jeu)
- [x] asset pixel art `assets/apixelkit/pitch/dugout.png` (96 × 40, fond transparent)
- [x] banc vu du dessus : on ne voit que le toit, pas les sièges ; l'ouverture est tournée vers le terrain
- [x] un banc par équipe sous la ligne de touche, avec fasce aux couleurs du club et nom abrégé
- [x] un entraîneur pixel art par équipe, debout dans la zone technique devant son banc
- [x] entraîneurs reculés derrière les panneaux publicitaires, bancs légèrement reculés
- [x] bande technique et ombres sous les bancs
- [x] animation d'attente et bras levés pendant la célébration
- [x] tests `tests/test_game_render.py`

### J18 — Stade : piste ovale et panneaux LED
- [x] pelouse périphérique (zone technique) entre le terrain et la piste
- [x] piste d'athlétisme beige en forme d'ovale (extrémités arrondies), pas un rectangle
- [x] lignes droites prolongées au-delà des coins : les virages ne touchent ni le terrain ni les pubs
- [x] marges caméra séparées en largeur et en hauteur pour garder le terrain lisible
- [x] caméra fixe : cadre le terrain et la zone technique, sans tout le stade
- [x] caméra de suivi : zoom restauré (1,55×) et piste visible seulement sur les bords
- [x] couloirs concentriques fins et peu contrastés
- [x] bancs et entraîneurs posés sur la pelouse, plus sur la piste
- [x] panneaux LED animés sur les quatre bords (SESENA, FOOTY SMA, MESA CUP…)
- [x] pub SESENA avec balayage lumineux animé
- [x] caméra qui coupe vers le banc de l'équipe qui marque
- [x] captures de vérification : vue complète, vue touche basse, célébration

### J19 — Contrôles caméra et noms
- [x] touche `I` : affiche / cache les noms des joueurs, avec statut `NAMES ON/OFF` dans le HUD
- [x] préférence conservée dans les réglages (`show_labels`)
- [x] plan caméra sur le banc raccourci à ~1,3 s pendant la célébration
- [x] écran de remplacements avec onglets HOME / AWAY : on peut modifier les deux équipes
- [x] sélection d'un joueur puis boutons de rôle GK / DEF / MID / FWD
- [x] le rôle GK reste unique et réservé aux joueurs gardiens
- [x] changements de rôle appliqués en même temps que les remplacements au prochain arrêt de jeu

### J20 — Refonte visuelle pixel art
- [x] polices pixel téléchargées : **Press Start 2P** (titres/boutons) et **Silkscreen** (texte)
- [x] licence OFL incluse dans `assets/fonts/`
- [x] palette unique bleu nuit / vert pelouse / orange / jaune / rouge sur tous les écrans
- [x] fond de stade pixel art commun (tribunes, foule, projecteurs, pelouse)
- [x] panneaux carrés avec ombre dure, bordures et coins pixel
- [x] boutons pixel avec bevel, états hover / pressed / selected / danger
- [x] titre principal avec trophée pixel et logo FOOTBALL SMA
- [x] titres de sections, overlays pause/mi-temps/fin de match et HUD assortis
- [x] captures : menu, sélection d'équipe, HUD de match

### J19 — Jeu complet : menus, lineups, chrono et côtés
- [x] `python main.py` : accueil, équipes, setup, composition, pré-match, match
- [x] `python main.py --test` : ancien viewer + démarrage immédiat
- [x] `teams/` : 10 clubs fictifs, 15 joueurs chacun, force/vitesse/attributs
- [x] formats 5v5 à 11v11 et formations correspondantes
- [x] composition avec drag & drop des joueurs et des positions x/y
- [x] bouton **SWITCH** après sélection de deux joueurs
- [x] chrono de match `00:00 → 45:00 → 90:00`, temps additionnel
- [x] coup d'envoi manuel (`ESPACE`/clic) et relance après chaque but
- [x] changement de côté à la mi-temps
- [x] changements préparés en match, appliqués au prochain but/mi-temps
- [x] HUD TV avec score, timer centré, stats, radar, panneaux LED
- [x] filet déformable et célébration du buteur vers le coin
- [x] sons Pixabay (public, but, sifflet) + sons UI générés, volume tacle réduit
- [x] tests `test_game_core.py`, `test_game_render.py`, `test_sprites.py` (137 tests verts)

## 4. Commandes prévues

```bash
# nouveau jeu complet
python main.py

# ancien viewer + match immédiat
python main.py --test
python main.py --test --config config/11v11_grand.json

# démo live (4 modes, ancien viewer)
python main.py --mode hybrid
python main.py --mode bdi_plan --seed 7

# tests
python -m pytest -q

# expériences (30 épisodes/config, mêmes seeds)
python -m football_sma.experiments --episodes 30 --train-episodes 20 --max-ticks 600

# trace JSONL d'un match
python main.py --mode hybrid --trace --max-ticks 600
```

## 5. Protocole expérimental (exécuté)

- Seeds d'évaluation : `0..29` (identiques pour les 4 configs).
- `max_ticks` par match : 600 pour le run final (configurable ; 1200 par défaut dans le CLI).
- HYBRIDE : 20 épisodes d'entraînement (Q persistant, ε décroissant de 0.5 à 0.05),
  puis évaluation avec `learning=False`, `ε=0`.
- Les autres configs n'apprennent pas.
- Métriques macro : buts, tirs, passes tentées/réussies, interceptions, pertes de balle,
  possession, replans, messages, récompense cumulée.
- Métriques micro : intention, module déclencheur, révisions, abandons d'intention,
  valeurs Q (trace).
- Agréger moyenne ± écart-type, produire `results/aggregate.csv` et des graphiques.

**Run réel effectué** : 30 épisodes × 600 ticks par configuration, 20 épisodes
d'entraînement, sorties dans `results/` (`summary.csv`, `aggregate.csv`,
`RESULTATS.md`, `comparison.png`, `training_curve.png`, `q_hybrid.json`, trace
d'exemple). Le rapport (`docs/RAPPORT.md`) reprend ces chiffres.

## 6. Risques et parades

| Risque | Parade |
|---|---|
| Matchs sans but (comportement trop passif) | récompenses intermédiaires + zone de tir + tirs cadrés |
| Q-learning instable / Q nul au départ | filtrage des actions indisponibles + ε décroissant + 20 épisodes |
| Explosion combinatoire du planificateur | état symbolique à 4 attributs, BFS profondeur ≤ 6 |
| Messages en boucle | throttling (1 requête / 20 ticks), livraison au tick suivant |
| Temps d'expériences trop long | mode headless, `collect_data=False`, `max_ticks` réglable, cache tactique par tick |
| Évaluation tactique coûteuse | cache `shot/pass/dribble` par joueur et par tick |
| Rendu et simulation couplés | `viewer.py` séparé, jamais importé par le modèle |

## 7. Correspondance avec la grille d'évaluation (20 pts)

| Critère (pts) | Où le vérifier |
|---|---|
| Architecture d'agent (3) | `agents.py`, `behaviours.py`, `docs/ARCHITECTURE.md`, `tests/test_architecture.py` |
| Croyances et révision (3) | `beliefs.py`, scénario B, `tests/test_beliefs.py` |
| BDI (3) | `agents.py` (`generate_desires`, `select_intention`), `tests/test_bdi.py` |
| Planification (3) | `planning.py`, `tests/test_planning.py`, scénario C |
| Communication / coordination (2) | `messages.py`, protocole REQUEST/CONFIRM, `tests/test_messages.py` |
| Apprentissage (3) | `learning.py`, récompenses dans `model.py`, `tests/test_learning.py`, scénario D |
| Expérimentation (2) | `experiments.py`, `results/aggregate.csv`, `results/RESULTATS.md` |
| Qualité code / rapport (1) | `README.md`, `docs/RAPPORT.md`, 137 tests verts, trace d'explicabilité |
