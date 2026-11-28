# JSON match configuration

The files in `config/` are used by the **legacy quick-match mode** (`--test`) and
by the experiment tools. The full game loads its clubs from `teams/`.

A configuration can define:

- the field size and goal width;
- the number of players per team and their roles (`GK`, `DEF`, `MID`, `FWD`);
- starting positions, individual speeds and attributes;
- ball physics (mass, friction, bounce, maximum speed);
- duel, goalkeeper and tactical thresholds.

Pass and shot speed are derived from player attributes (`strength`, `technique`,
`short_passing`, `long_passing`, `shot_power`, `composure`, `finishing`) and ball
physics, not from a single global constant.

## Usage

```bash
python main.py --test --config config/default_5v5.json
python main.py --test --config config/11v11_grand.json
python main.py --test --config config/3v3.json

python -m football_sma.experiments --config config/lent_5v5.json --episodes 10
```

CLI options (`--mode`, `--seed`, `--max-ticks`) override values from the JSON.

## Example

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
      {"role": "GK", "position": [0.055, 0.50], "speed": 2.0},
      {"role": "DEF", "position": [0.240, 0.50], "speed": 2.3},
      {"role": "FWD", "position": [0.650, 0.50], "speed": 2.7}
    ],
    "Blue": [
      {"role": "GK", "position": [0.055, 0.50], "speed": 2.0},
      {"role": "DEF", "position": [0.240, 0.50], "speed": 2.3},
      {"role": "FWD", "position": [0.650, 0.50], "speed": 2.7}
    ]
  }
}
```

## Coordinates

| Mode | Meaning |
|---|---|
| `own_goal` (default) | `x = 0` at the team's own goal, `x = 1` at the opponent goal; `y` from 0 (top) to 1 (bottom). |
| `field` | `x` and `y` normalized over the whole pitch, independent of the team. |
| `absolute` | `x` and `y` in pitch units, e.g. `[700, 250]`. |

With `own_goal`, both teams can use the same formation coordinates.

## Players

Each team is a list. Both teams may have different squad sizes.

```json
"teams": {
  "Red": [
    {"role": "GK", "position": [0.05, 0.5], "speed": 1.9},
    {"role": "DEF", "position": [0.25, 0.5], "speed": 2.2},
    {"role": "FWD", "position": [0.65, 0.5], "speed": 2.6}
  ],
  "Blue": [
    {"role": "GK", "position": [0.05, 0.5], "speed": 1.9}
  ]
}
```

Valid roles: `GK`, `DEF`, `MID`, `FWD`. Positions may also be written as
`{"x": 0.24, "y": 0.30}`.

Attributes use a 0-100 scale:

| Category | Attributes |
|---|---|
| physical | `pace`, `acceleration`, `stamina`, `strength`, `balance`, `agility` |
| passing / technique | `technique`, `short_passing`, `long_passing`, `vision`, `crossing`, `ball_control`, `first_touch`, `dribbling` |
| finishing | `finishing`, `shot_power`, `composure` |
| mental | `decisions`, `positioning`, `off_ball`, `work_rate`, `aggression` |
| defending | `defensive_awareness`, `tackling`, `interception`, `marking` |
| goalkeeper | `reflexes`, `handling`, `diving`, `gk_positioning`, `kicking` |

If `speed` is missing it is derived from pace:
`speed = 0.9 + pace * 0.024`.

## Ball and movement

- `radius`, `mass`: ball size and mass.
- `friction`, `drag`: ground and air resistance.
- `restitution`: bounce off posts and boundaries.
- `max_speed`: physical speed cap.
- `dribble_reach`: how far the foot can push the ball.
- `dribble_offset`: how far in front of the carrier the ball is pushed.
- `control_loss_distance`: beyond this distance the carrier loses the ball.
- `touch_cooldown`: ticks between two dribble touches.
- `dribble_speed_factor`: maximum speed of a pushed ball.
- `speed` on a player: movement per tick.
- `player_speed_scale`, `ball_speed_scale`: global multipliers.

The ball is **not glued** to the player. The carrier pushes it in small touches;
a sharp turn, a fast ball or a large distance can make him lose control. First
touch quality depends on `first_touch`, `composure` and ball speed.

## Duels

The loose-ball speed after a tackle is configurable:

- `loose_speed_base`: base speed;
- `loose_speed_edge_factor`: duel dominance;
- `loose_speed_charge_factor`: closing speed;
- `loose_speed_momentum_factor`: both players' momentum;
- `loose_speed_strength_factor`: strength difference;
- `loose_speed_random`: random variation;
- `loose_speed_min` / `loose_speed_max`: final bounds.

Lower `loose_speed_max` and/or `loose_speed_charge_factor` to keep loose balls
easier to recover.

## Goalkeeper

The goalkeeper states are `READY`, `DIVE`, `HOLD`, `GET_UP` and distribution.
`goalkeeper.dive_speed_factor` controls lateral dive speed.
