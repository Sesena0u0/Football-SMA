"""Protocole expérimental TP6.

- entraîne HYBRIDE sur plusieurs épisodes (Q persistant, ε décroissant) ;
- évalue les 4 configurations sur **les mêmes graines** ;
- exporte CSV, JSON (tables Q), graphiques et un Markdown de résultats.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from .config import MODES, SimConfig
from .metrics import aggregate, write_csv, write_results_markdown
from .model import SoccerModel


# ------------------------------------------------------------------ Q JSON
def q_to_json(data: dict[str, list[dict[Any, float]]]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for team, tables in data.items():
        payload[team] = [
            [
                {"state": list(state), "action": action, "value": value}
                for (state, action), value in table.items()
                if value != 0.0
            ]
            for table in tables
        ]
    return payload


def q_from_json(payload: dict[str, Any]) -> dict[str, list[dict[Any, float]]]:
    data: dict[str, list[dict[Any, float]]] = {}
    for team, tables in payload.items():
        data[team] = [
            {
                (tuple(item["state"]), item["action"]): float(item["value"])
                for item in table
            }
            for table in tables
        ]
    return data


# --------------------------------------------------------------- training
def train_hybrid(
    base_config: SimConfig,
    episodes: int,
    seed: int,
    epsilon_start: float = 0.5,
    epsilon_min: float = 0.05,
) -> tuple[SoccerModel, list[dict[str, Any]]]:
    cfg = replace(
        base_config,
        mode="hybrid",
        seed=seed,
        learn=True,
        epsilon=epsilon_start,
        epsilon_min=epsilon_min,
        collect_data=False,
        record_trace=False,
    )
    model = SoccerModel(cfg)
    model.set_epsilon(epsilon_start)
    decay = (
        (epsilon_min / epsilon_start) ** (1.0 / max(1, episodes - 1))
        if episodes > 1 and epsilon_start > 0
        else 1.0
    )

    rows: list[dict[str, Any]] = []
    for episode in range(1, episodes + 1):
        model.reset_match(kickoff_team="Red", reset_stats=True, reset_score=True)
        while not model.done:
            model.step()
        summary = model.summary()
        summary["episode"] = episode
        summary["epsilon"] = model.players[0].learner.epsilon if model.players[0].learner else 0.0
        rows.append(summary)
        print(
            f"  train {episode:02d}/{episodes} | buts={summary['goals']} "
            f"| passes={summary['passes_completed']}/{summary['passes']} "
            f"| R={summary['reward_total']:.1f} | Q={summary['q_updates']} "
            f"| ε={summary['epsilon']:.2f}"
        )
        model.set_epsilon(max(epsilon_min, model.players[0].learner.epsilon * decay))
    return model, rows


# ---------------------------------------------------------------- episodes
def run_episode(
    mode: str,
    seed: int,
    max_ticks: int,
    q_data: dict[str, Any] | None = None,
    collect_data: bool = False,
    trace: bool = False,
    base_config: SimConfig | None = None,
) -> tuple[SoccerModel, dict[str, Any]]:
    base = base_config or SimConfig()
    cfg = replace(
        base,
        mode=mode,
        seed=seed,
        max_ticks=max_ticks,
        learn=False,
        epsilon=0.0,
        collect_data=collect_data,
        record_trace=trace,
    )
    model = SoccerModel(cfg)
    if mode == "hybrid" and q_data is not None:
        model.load_q(q_json_ready(q_data))
    while not model.done:
        model.step()
    row = model.summary()
    row["episode_seed"] = seed
    return model, row


def q_json_ready(data: dict[str, Any]) -> dict[str, list[dict[Any, float]]]:
    """Accepte un export mémoire ou un payload JSON déjà converti."""
    first_team = next(iter(data.values())) if data else []
    if first_team and isinstance(first_team[0], list) and first_team[0] and isinstance(first_team[0][0], dict):
        return q_from_json(data)
    return data


# ------------------------------------------------------------------- plots
def _plot_all(aggregate_rows: list[dict[str, Any]], training_rows: list[dict[str, Any]], output: Path) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover
        print(f"  (graphiques ignorés : {exc})")
        return

    metrics = [
        ("goals_mean", "Buts / match"),
        ("shots_mean", "Tirs / match"),
        ("xg_avg_mean", "xG moyen par tir"),
        ("pass_success_mean", "Réussite des passes"),
        ("possession_red_pct_mean", "Possession Red (%)"),
        ("interceptions_mean", "Interceptions"),
        ("tackles_mean", "Tackles"),
        ("ball_losses_mean", "Pertes de balle"),
        ("replans_mean", "Replans"),
        ("messages_mean", "Messages"),
        ("reward_total_mean", "Récompense cumulée"),
        ("key_passes_mean", "Passes clés"),
    ]
    labels = [row["label"] for row in aggregate_rows]
    fig, axes = plt.subplots(3, 4, figsize=(16, 9))
    for axis, (key, title) in zip(axes.flat, metrics):
        values = [row.get(key, 0.0) for row in aggregate_rows]
        axis.bar(labels, values, color=["#d95f5f", "#5f8fd9", "#7fbf6a", "#c9a227"])
        axis.set_title(title)
        axis.tick_params(axis="x", rotation=20, labelsize=8)
        axis.grid(axis="y", alpha=0.25)
    fig.suptitle("Comparaison des configurations — football multi-agent")
    fig.tight_layout()
    fig.savefig(output / "comparison.png", dpi=140)
    plt.close(fig)

    if training_rows:
        episodes = [row["episode"] for row in training_rows]
        rewards = [row["reward_total"] for row in training_rows]
        goals = [row["goals"] for row in training_rows]
        epsilon = [row["epsilon"] for row in training_rows]

        fig, axes = plt.subplots(1, 3, figsize=(14, 4))
        axes[0].plot(episodes, rewards, marker="o", color="#c9a227")
        axes[0].set_title("Récompense par épisode")
        axes[1].plot(episodes, goals, marker="o", color="#5f8fd9")
        axes[1].set_title("Buts par épisode")
        axes[2].plot(episodes, epsilon, marker="o", color="#d95f5f")
        axes[2].set_title("ε (exploration)")
        for axis in axes:
            axis.grid(alpha=0.25)
            axis.set_xlabel("épisode")
        fig.tight_layout()
        fig.savefig(output / "training_curve.png", dpi=140)
        plt.close(fig)


# ------------------------------------------------------------------- main
def experiment_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Expériences football multi-agent")
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    parser.add_argument("--episodes", type=int, default=30, help="épisodes d'évaluation par config")
    parser.add_argument("--train-episodes", type=int, default=40)
    parser.add_argument("--seed-start", type=int, default=0)
    parser.add_argument("--max-ticks", type=int, default=None)
    parser.add_argument("--output", default="results")
    parser.add_argument("--config", default=None, help="fichier JSON de configuration")
    parser.add_argument("--collect", action="store_true", help="collecter les séries temporelles Mesa")
    parser.add_argument("--epsilon-start", type=float, default=0.5)
    parser.add_argument("--epsilon-min", type=float, default=0.05)
    parser.add_argument("--q", default="results/q_hybrid.json", help="table Q à recharger si pas d'entraînement")
    return parser


def run_experiments(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    output = Path(getattr(args, "output", "results"))
    output.mkdir(parents=True, exist_ok=True)

    modes = list(getattr(args, "modes", MODES) or MODES)
    episodes = int(getattr(args, "episodes", 30))
    train_episodes = int(getattr(args, "train_episodes", 40))
    seed_start = int(getattr(args, "seed_start", 0))
    collect_data = bool(getattr(args, "collect", False))
    epsilon_start = float(getattr(args, "epsilon_start", 0.5))
    epsilon_min = float(getattr(args, "epsilon_min", 0.05))
    config_path = getattr(args, "config", None)
    base_cfg = SimConfig.from_json(config_path) if config_path else SimConfig()

    max_ticks_arg = getattr(args, "max_ticks", None)
    if max_ticks_arg is not None:
        max_ticks = int(max_ticks_arg)
    elif config_path:
        max_ticks = base_cfg.max_ticks
    else:
        max_ticks = 1200

    base = replace(
        base_cfg,
        mode="reactive",
        max_ticks=max_ticks,
        learn=False,
        epsilon=0.0,
        collect_data=collect_data,
    )

    q_data: dict[str, Any] | None = None
    training_rows: list[dict[str, Any]] = []

    if "hybrid" in modes and train_episodes > 0:
        print(f"Entraînement HYBRIDE : {train_episodes} épisodes, {max_ticks} ticks")
        trained, training_rows = train_hybrid(
            base,
            episodes=train_episodes,
            seed=seed_start + 10_000,
            epsilon_start=epsilon_start,
            epsilon_min=epsilon_min,
        )
        q_data = trained.export_q()
        q_payload = q_to_json(q_data)
        (output / "q_hybrid.json").write_text(
            json.dumps(q_payload, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        write_csv(training_rows, output / "training_curve.csv")
        print(f"  Q exporté : {output / 'q_hybrid.json'}")
    elif "hybrid" in modes:
        q_path = Path(getattr(args, "q", "results/q_hybrid.json"))
        if q_path.exists():
            q_payload = json.loads(q_path.read_text(encoding="utf-8"))
            expected_tables = (
                len(base.rosters["Red"]) if base.rosters is not None else 5
            )
            if len(q_payload.get("Red", [])) != expected_tables:
                print(
                    "Table Q ignorée : elle ne correspond pas au nombre de joueurs "
                    "de la configuration."
                )
            else:
                q_data = q_from_json(q_payload)
                print(f"Q rechargé depuis {q_path} (pas d'entraînement)")
        else:
            print("Pas de table Q trouvée : HYBRIDE sera évalué avec la politique BDI/plan.")

    seeds = list(range(seed_start, seed_start + episodes))
    rows: list[dict[str, Any]] = []
    for mode in modes:
        print(f"Évaluation {mode} sur {len(seeds)} graines")
        for index, seed in enumerate(seeds, start=1):
            _model, row = run_episode(
                mode=mode,
                seed=seed,
                max_ticks=max_ticks,
                q_data=q_data,
                collect_data=collect_data,
                base_config=base,
            )
            rows.append(row)
            if index == 1 or index % 5 == 0 or index == len(seeds):
                print(
                    f"  {mode} {index:02d}/{len(seeds)} | buts={row['goals']} "
                    f"| passes={row['passes_completed']}/{row['passes']} "
                    f"| R={row['reward_total']:.1f}"
                )

    write_csv(rows, output / "summary.csv")
    aggregate_rows = aggregate(rows, group_key="mode")
    write_csv(aggregate_rows, output / "aggregate.csv")
    write_results_markdown(aggregate_rows, output / "RESULTATS.md", training_rows)
    _plot_all(aggregate_rows, training_rows, output)

    elapsed = time.perf_counter() - started
    print(f"\nTerminé en {elapsed:.1f}s")
    print(f"- {output / 'summary.csv'}")
    print(f"- {output / 'aggregate.csv'}")
    print(f"- {output / 'RESULTATS.md'}")
    if training_rows:
        print(f"- {output / 'training_curve.png'}")
    print(f"- {output / 'comparison.png'}")


if __name__ == "__main__":  # pragma: no cover
    run_experiments(experiment_parser().parse_args())
