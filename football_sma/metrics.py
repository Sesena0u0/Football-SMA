"""Métriques et exports (micro / macro).

Le modèle expose déjà ``summary()``. Ce module agrège les épisodes et produit
des CSV / Markdown faciles à réutiliser dans le rapport.
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path
from typing import Any, Iterable

from .config import MODE_LABELS


def write_csv(rows: list[dict[str, Any]], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _numeric_keys(rows: list[dict[str, Any]]) -> list[str]:
    keys: list[str] = []
    for key, value in rows[0].items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            keys.append(key)
    return keys


def aggregate(rows: list[dict[str, Any]], group_key: str = "mode") -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(str(row[group_key]), []).append(row)

    numeric = _numeric_keys(rows)
    output: list[dict[str, Any]] = []
    for group, group_rows in sorted(groups.items()):
        record: dict[str, Any] = {
            group_key: group,
            "label": MODE_LABELS.get(group, group),
            "episodes": len(group_rows),
        }
        for key in numeric:
            if key in (group_key, "seed", "episode_seed", "episode"):
                continue
            values = [float(row[key]) for row in group_rows]
            record[f"{key}_mean"] = round(statistics.fmean(values), 3)
            record[f"{key}_std"] = (
                round(statistics.stdev(values), 3) if len(values) > 1 else 0.0
            )
        output.append(record)
    return output


def markdown_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> str:
    header = "| " + " | ".join(label for _key, label in columns) + " |"
    separator = "|" + "|".join("---" for _ in columns) + "|"
    lines = [header, separator]
    for row in rows:
        cells = []
        for key, _label in columns:
            value = row.get(key, "")
            if isinstance(value, float):
                cells.append(f"{value:.2f}")
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_results_markdown(
    aggregate_rows: list[dict[str, Any]],
    path: str | Path,
    training_rows: list[dict[str, Any]] | None = None,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        ("label", "Configuration"),
        ("episodes", "Épisodes"),
        ("goals_mean", "Buts"),
        ("shots_mean", "Tirs"),
        ("xg_avg_mean", "xG moyen"),
        ("passes_mean", "Passes"),
        ("pass_success_mean", "Réussite passes"),
        ("possession_red_pct_mean", "Possession Red %"),
        ("interceptions_mean", "Interceptions"),
        ("tackles_mean", "Tackles"),
        ("ball_losses_mean", "Pertes"),
        ("replans_mean", "Replans"),
        ("messages_mean", "Messages"),
        ("reward_total_mean", "Récompense"),
    ]
    lines = [
        "# Résultats expérimentaux",
        "",
        "Généré automatiquement par `football_sma/experiments.py`.",
        "",
        "## Comparaison des configurations",
        "",
        markdown_table(aggregate_rows, columns),
        "",
        "## Lecture",
        "",
        "- Les quatre configurations utilisent les mêmes graines d'évaluation.",
        "- HYBRIDE est évalué après entraînement, avec `learning=False` et `epsilon=0`.",
        "- Les valeurs sont des moyennes sur les épisodes ; voir `aggregate.csv` pour les écarts-types.",
        "",
    ]
    if training_rows:
        last = training_rows[-1]
        lines += [
            "## Entraînement HYBRIDE",
            "",
            f"- épisodes : {len(training_rows)}",
            f"- récompense finale (dernier épisode) : {last.get('reward_total', 0):.2f}",
            f"- buts du dernier épisode : {last.get('goals', 0)}",
            f"- mises à jour Q cumulées : {last.get('q_updates', 0)}",
            "",
            "Voir `training_curve.png` et `training_curve.csv`.",
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")
