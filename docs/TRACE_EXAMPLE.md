# Exemples de traces d'explicabilité

Générées par `results/trace_example.jsonl` (mode HYBRIDE, 220 ticks).

## q-learning — tick 1

```json
{
  "tick": 1,
  "agent_id": 5,
  "team": "Red",
  "role": "MID",
  "state": "ATTACK",
  "rl_state": [
    "MIDDLE",
    "LOW",
    true,
    true,
    true,
    "LOW",
    1
  ],
  "beliefs": {
    "role": "MID",
    "team": "Red",
    "fatigue": 0.0,
    "ball_position": [
      394.0,
      250.0
    ],
    "ball_owner_id": 5,
    "ball_owner_team": "Red",
    "pressure": "LOW",
    "nearest_opponent_id": 10,
    "nearest_opponent_distance": 64.26797193960209,
    "best_mate_id": 3,
    "mate_free": true,
    "zone": "MIDDLE",
    "goal_distance": 420.0,
    "last_pass_target": 3
  },
  "desires": [
    "SCORE",
    "KEEP_POSSESSION",
    "PROGRESS"
  ],
  "intention": "SCORE",
  "plan": [
    "SHOOT"
  ],
  "plan_computed_for": "SCORE",
  "team_plan": [],
  "action": "PASS",
  "module": "q-learning",
  "q_value": 0.958406336435714,
  "reward": 0.0,
  "reason": "Q('MIDDLE', 'LOW', True, True, True, 'LOW', 1) -> PASS (epsilon=0.00)"
}
```

## plan — tick 1

```json
{
  "tick": 1,
  "agent_id": 5,
  "team": "Red",
  "role": "MID",
  "state": "ATTACK",
  "rl_state": [
    "MIDDLE",
    "LOW",
    true,
    true,
    true,
    "LOW",
    1
  ],
  "beliefs": {
    "role": "MID",
    "team": "Red",
    "fatigue": 0.0,
    "ball_position": [
      394.0,
      250.0
    ],
    "ball_owner_id": 5,
    "ball_owner_team": "Red",
    "pressure": "LOW",
    "nearest_opponent_id": 10,
    "nearest_opponent_distance": 64.26797193960209,
    "best_mate_id": 3,
    "mate_free": true,
    "zone": "MIDDLE",
    "goal_distance": 420.0,
    "last_pass_target": 3
  },
  "desires": [
    "SCORE",
    "KEEP_POSSESSION",
    "PROGRESS"
  ],
  "intention": "SCORE",
  "plan": [
    "SHOOT"
  ],
  "plan_computed_for": "SCORE",
  "team_plan": [],
  "action": "PASS",
  "module": "q-learning",
  "q_value": 0.958406336435714,
  "reward": 0.0,
  "reason": "Q('MIDDLE', 'LOW', True, True, True, 'LOW', 1) -> PASS (epsilon=0.00)"
}
```

## reactive — tick 65

```json
{
  "tick": 65,
  "agent_id": 11,
  "team": "Blue",
  "role": "FWD",
  "state": "CHASE",
  "rl_state": [
    "ATTACKING",
    "HIGH",
    false,
    true,
    true,
    "LOW",
    3
  ],
  "beliefs": {
    "role": "FWD",
    "team": "Blue",
    "fatigue": 0.0,
    "ball_position": [
      263.22194819323204,
      230.0482949487528
    ],
    "ball_owner_id": null,
    "ball_owner_team": null,
    "pressure": "HIGH",
    "nearest_opponent_id": 4,
    "nearest_opponent_distance": 19.38655158985432,
    "best_mate_id": 8,
    "mate_free": true,
    "zone": "ATTACKING",
    "goal_distance": 240.9243843051014
  },
  "desires": [
    "RECOVER_BALL"
  ],
  "intention": "RECOVER_BALL",
  "plan": [],
  "plan_computed_for": "RECOVER_BALL",
  "team_plan": [],
  "action": "AVOID_COLLISION",
  "module": "reactive",
  "q_value": 0.0,
  "reward": 0.0,
  "reason": "urgence réactive : AVOID_COLLISION"
}
```
