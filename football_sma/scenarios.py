"""Scénarios expérimentaux guidés A → D du sujet.

Exécution :

    python -m football_sma.scenarios

Chaque scénario produit un petit rapport lisible et, pour A/B/C, des assertions
qui vérifient le mécanisme visé. Le scénario D compare deux fonctions de
récompense sur quelques épisodes d'entraînement.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from .beliefs import BeliefBase
from .behaviours import production_decision, reactive_layer
from .config import SimConfig
from .experiments import q_from_json
from .messages import INFORM, Message
from .model import SoccerModel


def _red_mid(model: SoccerModel):
    return next(p for p in model.team_players["Red"] if p.role == "MID")


def _blue_def(model: SoccerModel):
    return next(p for p in model.team_players["Blue"] if p.role == "DEF")


# ------------------------------------------------------------------ A
def scenario_a(q_path: str | None = None) -> dict[str, Any]:
    """Pression sur le porteur : règle, couche réactive, décision apprise."""
    cfg = SimConfig(mode="hybrid", seed=21, max_ticks=200, collect_data=False, learn=False)
    model = SoccerModel(cfg)
    if q_path and Path(q_path).exists():
        model.load_q(q_from_json(json.loads(Path(q_path).read_text(encoding="utf-8"))))

    carrier = _red_mid(model)
    defender = _blue_def(model)
    model.space.move_agent(
        defender, (carrier.pos[0] + 16.0, carrier.pos[1])
    )
    carrier.revise_beliefs_from(carrier.perceive())

    desires = carrier.generate_desires()
    rule_action, rule_name = production_decision(carrier)
    urgent = reactive_layer(carrier)
    q_action = carrier.choose_q_action(rule_action)

    result = {
        "pressure": carrier.pressure,
        "desires": desires,
        "rule": f"{rule_name} -> {rule_action.name}",
        "reactive": urgent.name if urgent is not None else None,
        "learned": q_action.name,
        "q_values": carrier.learner.values(carrier.rl_state()) if carrier.learner else {},
    }
    assert result["pressure"] == "HIGH"
    assert "KEEP_POSSESSION" in desires
    print("Scénario A — pression sur le porteur")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


# ------------------------------------------------------------------ B
def scenario_b() -> dict[str, Any]:
    """Information contradictoire : perception vs message ancien."""
    base = BeliefBase()
    base.revise("ball_position", (40, 20), "perception", 10, 1.0)
    before = base.get("ball_position")
    base.revise("ball_position", (35, 20), "agent:7", 4, 0.7)
    after_old_message = base.get("ball_position")
    base.revise("ball_position", (35, 20), "agent:7", 12, 1.0)
    after_confident_message = base.get("ball_position")

    result = {
        "perception": before,
        "after_old_low_confidence_message": after_old_message,
        "after_recent_high_confidence_message": after_confident_message,
    }
    assert after_old_message == (40, 20)
    assert after_confident_message == (35, 20)
    print("Scénario B — information contradictoire")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


# ------------------------------------------------------------------ C
def scenario_c() -> dict[str, Any]:
    """Plan devenu impossible : la cible est marquée avant la passe."""
    cfg = SimConfig(mode="hybrid", seed=22, max_ticks=200, collect_data=False, learn=False)
    model = SoccerModel(cfg)
    carrier = _red_mid(model)
    mate = next(p for p in model.team_players["Red"] if p.role == "FWD")
    defender = _blue_def(model)

    carrier.intention = "SCORE"
    carrier.current_plan = ["PASS_FORWARD", "SHOOT"]
    carrier.plan_computed_for = "SCORE"
    carrier.pass_confirmed_by = mate.unique_id

    # L'adversaire ferme la ligne : le coéquipier est marqué.
    model.space.move_agent(defender, (mate.pos[0] + 12.0, mate.pos[1]))
    mate.beliefs.revise("pressure", "HIGH", "perception", model.match_tick, 1.0)
    carrier.inbox.append(
        Message(mate.unique_id, carrier.unique_id, INFORM, "I_AM_MARKED", {}, model.match_tick)
    )
    carrier.process_messages()
    invalidated = carrier.current_plan == []

    # Replanification : un autre coéquipier ou une progression en dribble.
    new_plan = carrier.plan_for("SCORE")
    result = {
        "plan_invalidated": invalidated,
        "intention_kept": carrier.intention,
        "new_plan": new_plan,
        "new_best_mate": carrier.best_mate().role if carrier.best_mate() else None,
    }
    assert invalidated
    assert carrier.intention == "SCORE"
    print("Scénario C — plan devenu impossible")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


# ------------------------------------------------------------------ D
def _train_with_rewards(
    rewards: dict[str, float],
    episodes: int,
    max_ticks: int,
    seed: int,
) -> dict[str, Any]:
    cfg = SimConfig(
        mode="hybrid",
        seed=seed,
        max_ticks=max_ticks,
        learn=True,
        epsilon=0.35,
        epsilon_min=0.05,
        collect_data=False,
        rewards=rewards,
    )
    model = SoccerModel(cfg)
    totals = {"passes": 0, "passes_completed": 0, "passes_progressive": 0, "goals": 0}
    for _ in range(episodes):
        model.reset_match(kickoff_team="Red", reset_stats=True, reset_score=True)
        while not model.done:
            model.step()
        summary = model.summary()
        for key in totals:
            totals[key] += int(summary[key])
        current_epsilon = model.players[0].learner.epsilon if model.players[0].learner else 0.0
        model.set_epsilon(max(0.05, current_epsilon * 0.7))

    totals["pass_success"] = (
        totals["passes_completed"] / totals["passes"] if totals["passes"] else 0.0
    )
    totals["progressive_ratio"] = (
        totals["passes_progressive"] / totals["passes_completed"]
        if totals["passes_completed"]
        else 0.0
    )
    return totals


def scenario_d(episodes: int = 6, max_ticks: int = 800) -> dict[str, Any]:
    """Mauvais raccourci : récompenser la passe sans récompenser la progression."""
    base_rewards = SimConfig().rewards

    bad_rewards = dict(base_rewards)
    bad_rewards.update(
        {
            "pass_success": 6.0,
            "pass_progressive": 0.0,
            "shot_zone_entry": 0.0,
            "goal": 0.0,
            "ball_loss": 0.0,
            "long_shot_miss": 0.0,
            "bad_shot": 0.0,
            "key_pass": 0.0,
            "tackle": 0.0,
        }
    )
    good_rewards = dict(base_rewards)

    bad = _train_with_rewards(bad_rewards, episodes, max_ticks, seed=41)
    good = _train_with_rewards(good_rewards, episodes, max_ticks, seed=41)
    result = {"bad_reward": bad, "good_reward": good}
    print("Scénario D — apprentissage d'un mauvais raccourci")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


# ------------------------------------------------------------------ CLI
def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Scénarios guidés A → D")
    parser.add_argument("--q", default="results/q_hybrid.json")
    parser.add_argument("--episodes-d", type=int, default=6)
    parser.add_argument("--max-ticks", type=int, default=800)
    parser.add_argument("--out", default="results/SCENARIOS.md")
    args = parser.parse_args(argv)

    results = {
        "A": scenario_a(args.q),
        "B": scenario_b(),
        "C": scenario_c(),
        "D": scenario_d(args.episodes_d, args.max_ticks),
    }

    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Scénarios expérimentaux guidés",
        "",
        "## A — Pression sur le porteur",
        "",
        "```json",
        json.dumps(results["A"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## B — Information contradictoire",
        "",
        "```json",
        json.dumps(results["B"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## C — Plan devenu impossible",
        "",
        "```json",
        json.dumps(results["C"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## D — Mauvais raccourci",
        "",
        "```json",
        json.dumps(results["D"], ensure_ascii=False, indent=2),
        "```",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nRapport écrit : {path}")


if __name__ == "__main__":  # pragma: no cover
    main()
