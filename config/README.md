# Configuration JSON des joueurs et du ballon

Les fichiers de ce dossier permettent de définir librement :

- le nombre de joueurs par équipe ;
- le rôle de chaque joueur (`GK`, `DEF`, `MID`, `FWD`) ;
- sa position de départ ;
- sa vitesse ;
- ses attributs (force, technique, passe, finition, réflexes du gardien…) ;
- la physique du ballon (masse, friction, rebond, vitesse maximale) ;
- la taille du terrain, les duels et les seuils tactiques.

La vitesse d'une passe ou d'un tir n'est plus une constante du ballon : elle est
calculée à partir des attributs du joueur (`strength`, `technique`,
`short_passing`, `long_passing`, `shot_power`, `composure`, `finishing`) et de la
physique du ballon. Plus un joueur est fort et technique, plus son ballon part
vite et précisément.

## Utilisation

```bash
# Démo avec la configuration par défaut
python main.py --config config/default_5v5.json

# Terrain complet / caméra qui suit le ballon (C dans la fenêtre)
python main.py --config config/11v11_grand.json
python main.py --config config/lent_5v5.json
python main.py --config config/3v3.json
```

# Expériences avec une configuration personnalisée
python -m football_sma.experiments --config config/lent_5v5.json --episodes 10

Les options de la ligne de commande (`--mode`, `--seed`, `--max-ticks`) écrasent
celles du JSON si elles sont fournies.

## Structure

```json
{
  "field": {
    "width": 800,
    "height": 500,
    "goal_width": 160,
    "player_radius": 10,
    "control_radius": 17
  },
  "ball": {
    "radius": 7,
    "mass": 0.43,
    "friction": 0.985,
    "drag": 0.0015,
    "restitution": 0.55,
    "max_speed": 30,
    "kick_cooldown": 3,
    "dribble_reach": 27,
    "dribble_offset": 13,
    "control_loss_distance": 48,
    "touch_cooldown": 3,
    "dribble_speed_factor": 1.35
  },
  "coordinates": "own_goal",
  "player_speed_scale": 1.0,
  "ball_speed_scale": 1.0,
  "duels": {
    "contact_margin": 6,
    "cooldown": 12,
    "loose_ball_lock": 4,
    "stumble_ticks": 10,
    "fall_ticks": 24,
    "control_cooldown": 3,
    "loose_speed_base": 2.4,
    "loose_speed_edge_factor": 0.10,
    "loose_speed_charge_factor": 0.18,
    "loose_speed_momentum_factor": 0.35,
    "loose_speed_strength_factor": 0.025,
    "loose_speed_random": 0.35,
    "loose_speed_min": 1.5,
    "loose_speed_max": 9.0
  },
  "tactics": {
    "min_shot_xg": 0.12,
    "min_pass_score": 0.52
  },
  "simulation": {
    "mode": "hybrid",
    "max_ticks": 2000,
    "seed": 1,
    "collect_interval": 10,
    "collect_data": true,
    "record_trace": false,
    "learn": false,
    "epsilon": 0.2,
    "epsilon_min": 0.05,
    "epsilon_decay": 0.995,
    "alpha": 0.2,
    "gamma": 0.95
  },
  "teams": {
    "Red": [
      {
        "role": "GK",
        "position": [0.055, 0.50],
        "speed": 2.0,
        "attributes": {"reflexes": 80, "handling": 78, "diving": 76, "gk_positioning": 82}
      },
      {
        "role": "MID",
        "position": [0.430, 0.50],
        "speed": 2.5,
        "attributes": {"short_passing": 84, "long_passing": 76, "vision": 80, "technique": 80}
      },
      {
        "role": "FWD",
        "position": [0.650, 0.50],
        "speed": 2.7,
        "attributes": {"finishing": 84, "shot_power": 80, "composure": 78}
      }
    ],
    "Blue": [
      {"role": "GK",  "position": [0.055, 0.50], "speed": 2.0},
      {"role": "DEF", "position": [0.240, 0.50], "speed": 2.3},
      {"role": "FWD", "position": [0.650, 0.50], "speed": 2.7}
    ]
  }
}
```

## Coordonnées

Le champ `coordinates` accepte trois modes :

| Mode | Signification |
|---|---|
| `"own_goal"` (défaut) | `x = 0` sur **son propre but**, `x = 1` sur le but adverse ; `y` de 0 (haut) à 1 (bas). Idéal pour décrire chaque équipe de façon symétrique. |
| `"field"` | `x` et `y` normalisés sur tout le terrain, de 0 à 1, indépendamment de l'équipe. |
| `"absolute"` | `x` et `y` en unités du terrain (ex. `[700, 250]`). |

Avec `"own_goal"`, un joueur Blue avec `position: [0.055, 0.50]` est devant **son**
but (à droite de l'écran), pas devant celui de Red.

## Joueurs

Chaque équipe est une liste. Le nombre de joueurs est libre (minimum 1) et les
deux équipes peuvent avoir des effectifs différents :

```json
"teams": {
  "Red":  [{"role": "GK", "position": [0.05, 0.5], "speed": 1.9}],
  "Blue": [
    {"role": "GK",  "position": [0.05, 0.5], "speed": 1.9},
    {"role": "DEF", "position": [0.25, 0.5], "speed": 2.2},
    {"role": "FWD", "position": [0.65, 0.5], "speed": 2.6}
  ]
}
```

Rôles acceptés : `GK`, `DEF`, `MID`, `FWD`.
La position peut aussi être écrite `{"x": 0.24, "y": 0.30}`.

Chaque joueur peut avoir un bloc `attributes` (0–100). Les plus utilisés :

| Catégorie | Attributs |
|---|---|
| physique | `pace`, `acceleration`, `stamina`, `strength`, `agility` |
| passe / technique | `technique`, `short_passing`, `long_passing`, `vision`, `crossing`, `ball_control`, `first_touch`, `dribbling` |
| finition | `finishing`, `shot_power`, `composure` |
| mental | `decisions`, `positioning`, `off_ball`, `work_rate`, `aggression` |
| défense | `defensive_awareness`, `tackling`, `interception`, `marking` |
| gardien | `reflexes`, `handling`, `diving`, `gk_positioning`, `kicking` |

Si `speed` est absent, il est déduit de `pace` :
`speed = 0.9 + pace × 0.024`.

## Physique du ballon et vitesses

- `radius`, `mass` : taille et masse du ballon.
- `friction`, `drag` : ralentissement au sol et résistance de l'air.
- `restitution` : rebond sur les poteaux/limites.
- `max_speed` : plafond physique.
- `dribble_reach` : distance maximale du pied pour pousser le ballon.
- `dribble_offset` : distance visée devant le porteur.
- `control_loss_distance` : au-delà, le porteur perd le ballon.
- `touch_cooldown` : ticks entre deux touches de dribble.
- `dribble_speed_factor` : vitesse maximale du ballon poussé.
- `speed` d'un joueur : déplacement par tick.
- `player_speed_scale` et `ball_speed_scale` : multiplicateurs globaux.

Le ballon n'est **pas collé** au joueur : il reste physique. Le porteur le
pousse par petites impulsions ; un virage trop sec, un ballon trop rapide ou une
distance trop grande peut lui faire perdre le contrôle. La réception dépend de
`first_touch`, `composure` et de la vitesse du ballon.

La vitesse de passe dépend du type de passe, de la distance, de `strength`,
`technique`, `short_passing`/`long_passing`/`crossing` et de la fatigue.
La vitesse de tir dépend de `shot_power`, `technique` et `composure`.
La précision dépend de `technique`, `vision`, `finishing`, `composure` et de la
pression adverse.

## Récupération / duel

La vitesse du ballon libéré après un tacle est maintenant réglable :

- `loose_speed_base` : vitesse minimale de base ;
- `loose_speed_edge_factor` : part liée à la domination du duel ;
- `loose_speed_charge_factor` : part liée à la vitesse de charge ;
- `loose_speed_momentum_factor` : part liée au momentum des deux joueurs ;
- `loose_speed_strength_factor` : part liée à l'écart de force ;
- `loose_speed_random` : variation aléatoire (±35 %) ;
- `loose_speed_min` / `loose_speed_max` : bornes finales.

Pour rendre les ballons plus faciles à récupérer, baisse `loose_speed_max` et/ou
`loose_speed_charge_factor`. Pour des ballons qui fusent après un gros choc,
augmente ces valeurs.

## Gardien

Le gardien possède un état visible :

- `READY` : debout, il se replace ;
- `DIVE` : il plonge, son corps devient un **rectangle allongé latéralement** ;
- `GET_UP` : il se relève, il ne peut pas bouger pendant quelques ticks ;
- `HOLD` : il a le ballon à la main et prépare la relance.

Il peut capter, parer (le ballon repart selon le point de contact et la
puissance), ou dégager longuement. Ses attributs `reflexes`, `handling`,
`diving` et `gk_positioning` déterminent ses chances. La vitesse du plongeon est
réglable via `"goalkeeper": {"dive_speed_factor": 1.25}`.

Il peut aussi sortir en 1-contre-1 dans sa surface (`rush_distance`) et bloquer
au pied hors de la surface, sans utiliser les mains. Les dimensions de la zone
où les mains sont autorisées sont réglables via
`hand_area_width_factor` et `hand_area_height_factor`.

## Jeu plus lent

`default_5v5.json` est la configuration **lente par défaut** ; `rapide_5v5.json`
conserve l'ancienne version plus rapide. `lent_5v5.json` est un exemple
supplémentaire de réglage lent.

