# Architecture du système

## 1. Vue d'ensemble

```mermaid
flowchart LR
    CFG[config.py<br/>SimConfig] --> MODEL[model.py<br/>SoccerModel]
    MODEL --> SPACE[ContinuousSpace]
    MODEL --> BALL[ball.py<br/>Ball]
    MODEL --> PLAYERS[agents.py<br/>PlayerAgent ×10]
    PLAYERS --> BEH[behaviours.py<br/>FSM + subsomption + règles]
    PLAYERS --> TACT[ tactics.py<br/>xG, lignes de passe, pressing]
    PLAYERS --> ATTR[attributes.py<br/>attributs 0–100]
    PLAYERS --> KICK[kick.py<br/>force / technique]
    PLAYERS --> GK[goalkeeper.py<br/>DIVE / GET_UP / HOLD]
    PLAYERS --> BELIEFS[beliefs.py<br/>croyances + révision]
    PLAYERS --> PLAN[planning.py<br/>BFS + plans multi-agents]
    PLAYERS --> LEARN[learning.py<br/>Q-learning]
    PLAYERS --> MSG[messages.py<br/>bus + performatifs]
    MODEL --> METRICS[metrics.py<br/>agrégation]
    MODEL --> EXP[experiments.py<br/>protocole]
    EXP --> RESULTS[(results/)]
    MODEL --> VIEW[viewer.py<br/>pygame]
    VIEW --> USER((démonstration))
```

Le **modèle** ne dépend jamais de pygame. `viewer.py` est un observateur qui lit
l'état du modèle ; c'est ce qui permet les expériences headless.

## 2. Cycle d'un joueur

```mermaid
flowchart TD
    A[step] --> B[perceive]
    B --> C[revise_beliefs_from]
    C --> D{communication ?}
    D -- oui --> E[process_messages + maybe_communicate]
    D -- non --> F
    E --> F[update_fsm_state]
    F --> G{couche réactive<br/>urgence ?}
    G -- oui --> H[action urgente]
    G -- non --> I{BDI ?}
    I -- non --> J[règles de production / FSM]
    I -- oui --> K[désirs → intention]
    K --> L{planification ?}
    L -- oui --> M[plan + replan]
    L -- non --> N[action pour l'intention]
    M --> O
    N --> O
    J --> O
    H --> O
    O{porteur :<br/>évaluation tactique} --> P{hybride ?}
    P -- oui --> Q[Q-learning<br/>PASS / DRIBBLE / SHOOT]
    P -- non --> R[exécution]
    Q --> R
    R --> S[trace d'explicabilité]
```

Arbitrage (ordre du sujet) :

1. urgence réactive (interception, protection, collision) ;
2. intention BDI ;
3. planification si l'intention demande plusieurs actions ;
4. communication pour compléter les croyances / synchroniser ;
5. Q-learning pour choisir entre actions concurrentes du porteur.

## 3. Modes et capacités

| Mode | Réactif | Croyances | BDI | Plan | Communication | Q-learning |
|---|---|---|---|---|---|---|
| `reactive` | ✔ | perception | – | – | – | – |
| `bdi` | ✔ | ✔ | ✔ | – | – | – |
| `bdi_plan` | ✔ | ✔ | ✔ | ✔ | – | – |
| `hybrid` | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |

Le même code sert aux quatre modes : `SimConfig.use_bdi`, `use_planning`,
`use_communication`, `use_learning`.

## 4 bis. Évaluation tactique (couche `tactics.py`)

Avant toute décision, le porteur compare trois familles d'options :

- **tir** : `xG` approximatif calculé à partir de la distance, de l'angle sous
  lequel il voit la cage, du nombre de défenseurs dans le cône et de la position
  du gardien ;
- **passe** : pour *chaque* coéquipier, on mesure la ligne de passe (distance
  minimale des adversaires au segment), l'ouverture du receveur, la progression
  vers le but, la distance et le danger créé (xG du receveur) ;
- **dribble** : espace devant le porteur, pression adverse, distance au bord.

Les règles de production, le BDI et la planification utilisent ces scores : un
tir n'est déclenché que si sa qualité est suffisante ; une passe n'est préférée
que si elle progresse ou crée une menace. Le Q-learning choisit ensuite parmi les
actions réellement disponibles.

Hors du porteur, `tactics.py` fournit aussi :

- la **discipline de poste** : chaque rôle a une zone et des limites de
  progression. Un défenseur peut monter jusqu'à ~46 % du terrain quand son
  équipe attaque, mais redescend sous ~32 % en défense ; un attaquant reste haut
  (≥ 40 %) même quand l'adversaire a le ballon ;
- le **pressing** : un seul joueur de champ (deux si le ballon est dans le tiers
  défensif) chasse/presse ; les autres gardent leur forme et marquent leur zone ;
- le **soutien** : largeur et profondeur selon le rôle (`DEF`, `MID`, `FWD`) ;
- les **duels** : dans `model.py`, un adversaire proche peut tacler et récupérer
  le ballon, avec un temps de récupération ;
- le **flottement de poste** : chaque joueur a un petit offset erratique dans sa
  zone (`roam_offset`) pour éviter l'effet robot ;
- l'**anti-répétition** : les combinaisons de passe répétées sont pénalisées,
  l'urgence offensive augmente quand l'équipe ne tire plus, et les cibles
  récentes sont évitées.

## 4 quater. Ballon libre, touches et mouvement

Le ballon n'est pas collé au porteur. `ball.owner` garde le rôle de
**contrôleur logique**, mais la position du ballon reste physique :

- à chaque tick, le porteur peut donner une impulsion de touche vers un point
  devant lui (`dribble_reach`, `touch_cooldown`) ;
- si le ballon est trop loin (`control_loss_distance`), il perd le contrôle ;
- une réception dépend de `first_touch`, `composure` et de la vitesse du ballon ;
- les passes/tirs libèrent le ballon ; il voyage, rebondit et peut être intercepté.

Le déplacement des joueurs est inertiel (`movement.py`) : accélération,
décélération, rotation limitée par `agility`, impossibilité de faire un demi-tour
instantané. Un dribble rapide ou un virage sec peut donc faire échapper le
ballon.

## 4 ter. Configuration JSON
`SimConfig.from_json(path)` permet de définir :

- le nombre de joueurs par équipe et, pour chacun, son rôle (`GK`, `DEF`, `MID`,
  `FWD`), sa position et sa vitesse ;
- les vitesses de passe et de tir, la friction du ballon ;
- le terrain, les duels et les seuils tactiques ;
- le mode de simulation, les ticks et la graine.

Les coordonnées peuvent être exprimées depuis son propre but (`own_goal`), sur
tout le terrain (`field`) ou en unités absolues (`absolute`). Chaque joueur peut
recevoir des attributs (force, technique, passe, finition, réflexes, etc.) ; la
vitesse de passe/tir est calculée à partir de ces attributs, pas d'une constante
globale. Le schéma complet et des exemples sont dans `config/README.md`
(`default_5v5.json`, `rapide_5v5.json`, `lent_5v5.json`, `3v3.json`).

## 4. Modèle de jeu

- Terrain continu 800 × 500, buts de 160 de haut.
- 5 joueurs par équipe : `GK, DEF, DEF, MID, FWD`.
- Red attaque vers la droite, Blue vers la gauche.
- Le ballon est un objet physique libre ; le porteur le pousse par touches.
- Capture : joueur le plus proche dans un rayon de contrôle, avec une première
  touche qui peut échouer si le ballon est trop rapide.
- But : le ballon franchit la ligne dans le cadre, entre dans le filet, y est
  retenu par la physique de la toile, puis remis en jeu après une courte pause.
- Les chevauchements sont résolus par une poussée symétrique.

## 5. Croyances (TP2)

`Belief(value, source, tick, confidence)`.

Sources : `perception`, `deduction`, `self`, `agent:<id>`.
Politique de révision :

1. une confiance supérieure gagne ;
2. à confiance égale, le tick le plus récent gagne ;
3. sinon, l'ancienne croyance est conservée.

Types de croyances présentes : environnementales (`ball_position`, `zone`,
`goal_distance`), relationnelles (`nearest_opponent`, `best_mate`, `pressure`),
sociales (`role`, `team`), personnelles (`fatigue`, `last_action`,
`pass_confirmed`).

## 6. Planification (TP3)

État symbolique :

```
(HAS_BALL | BALL_DEFENSIVE | BALL_MIDDLE | BALL_ADVANCED, MATE_FREE)
```

Actions :

| Action | Préconditions | Ajoute | Supprime |
|---|---|---|---|
| `DRIBBLE_FORWARD` | `HAS_BALL` | `BALL_ADVANCED` | `BALL_MIDDLE`, `BALL_DEFENSIVE` |
| `PASS_FORWARD` | `HAS_BALL`, `MATE_FREE` | `BALL_ADVANCED` | `BALL_MIDDLE`, `BALL_DEFENSIVE` |
| `RUN_INTO_SPACE` | `HAS_BALL` | `SPACE_CREATED` | – |
| `SHOOT` | `HAS_BALL`, `BALL_ADVANCED` | `SHOT_CREATED` | – |

Le planificateur est un BFS. Le plan est exécuté en **boucle fermée** : si la
précondition de la tête de plan n'est plus vraie (ou si le porteur est pressé
alors qu'un coéquipier est libre), le plan est recalculé (`replans`).

Plan multi-agent : `PlannedAction(actor_id, name, target_id, earliest_tick, zone)`
avec détection de conflits (`same_actor`, `same_target`, `same_zone`) et
ordonnancement (`resolve_conflicts`).

## 7 bis. Gardien

Le gardien est un agent à état : `READY`, `DIVE`, `GET_UP`, `HOLD`.

- `READY` : il se place sur la ligne, suit l'angle du ballon.
- `DIVE` : il plonge latéralement ; sa zone de couverture devient une bande
  verticale (18 × 44 pixels à l'écran), sa vitesse de déplacement est ~1,25×
  sa marche. La direction est **verrouillée** jusqu'à la chute.
- `GET_UP` : il reste au sol ~30 ticks avant de pouvoir bouger à nouveau.
- `HOLD` : il a le ballon à la main, attend quelques ticks puis dégage long.

Une balle facile est captée ; une balle tendue est parée. La parade part dans la
direction du point de contact (haut/bas) et peut finir en corner ou revenir dans
le jeu. Les chances dépendent de `reflexes`, `handling`, `diving` et
`gk_positioning`. Le rendu utilise les sprites `dive_left` / `dive_right` de
`assets/apixelkit` (via `sprites.py`) ; le sens du plongeon vient de
`gk_dive_dir` et l'image est tournée de 90° pour un plongeon vertical.

## 7. Communication (TP4)
```mermaid
sequenceDiagram
    participant A1 as A1 (porteur)
    participant BUS as Bus différé
    participant A2 as A2 (coéquipier)
    A1->>BUS: REQUEST RUN_INTO_SPACE
    BUS->>A2: livraison tick+1
    A2->>A2: can_do ? (pression)
    A2->>BUS: CONFIRM
    BUS->>A1: livraison tick+1
    A1->>A1: engagement + plan multi-agent
    A2->>BUS: INFORM I_AM_MARKED (si marqué)
    BUS->>A1: invalidation du plan
```

Le bus livre au tick suivant pour éviter que l'ordre mélangé des agents ne
change le résultat.

## 8. Apprentissage (TP5)

État : `(zone, pressure, has_ball, mate_free, lane_open, shot_bin, defenders_near)`.

```
zone ∈ {DEFENSIVE, MIDDLE, ATTACKING}
pressure ∈ {LOW, HIGH}
lane_open ∈ {True, False}      # une passe sûre et utile existe
shot_bin ∈ {LOW, MID, HIGH}    # qualité du tir (xG)
defenders_near ∈ {0,1,2,3}     # adversaires à moins de 90 unités
```

Actions du porteur : `PASS`, `DRIBBLE`, `SHOOT`. Mise à jour :

```
Q(s,a) ← Q(s,a) + α [ r + γ max_a' Q(s',a') − Q(s,a) ]
```

| Événement | Récompense |
|---|---|
| but | +20 (+4 aux coéquipiers) |
| passe réussie progressive | +3 |
| passe réussie neutre | +1 |
| entrée en zone de tir | +2 |
| perte de balle / interception | −6 |
| tir lointain raté | −3 |

Les récompenses d'événement créditent l'action et l'état stockés au moment de
l'action (contexte de passe/tir), ce qui évite de créditer la mauvaise action
plusieurs ticks plus tard.

## 9. Trace d'explicabilité

Chaque décision produit (si `record_trace=True`) :

```json
{
  "tick": 42,
  "agent_id": 5,
  "team": "Red",
  "role": "MID",
  "state": "ATTACK",
  "beliefs": {"ball_position": [400, 250], "pressure": "HIGH",
               "best_mate_id": 7, "mate_free": true},
  "desires": ["SCORE", "KEEP_POSSESSION", "PROGRESS"],
  "intention": "SCORE",
  "plan": ["DRIBBLE_FORWARD", "SHOOT"],
  "team_plan": [{"actor": 7, "name": "RUN_INTO_SPACE", "tick": 42}],
  "action": "PASS",
  "module": "planning",
  "q_value": 0.0,
  "reason": "intention SCORE ; plan ['DRIBBLE_FORWARD', 'SHOOT']"
}
```

Export : `results/trace_<mode>_<seed>.jsonl`.

## 10. Métriques

**Micro** : intention courante, module déclencheur, révisions de croyances,
replans, messages, valeur Q, abandons d'intentions, qualité de tir (xG), passes
clés, tackles.

**Macro** : buts, tirs, xG moyen, passes tentées/réussies/progressives,
interceptions, pertes de balle, possession, récompense cumulée, dispersion (via
positions dans la collecte Mesa).

Collecte : `mesa.DataCollector` (`model_reporters`, `agent_reporters`), plus un
`summary()` par épisode exporté en CSV.
