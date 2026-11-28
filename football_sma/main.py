"""CLI entry point: full game, legacy live viewer or experiments.

Examples:

    python main.py
    python main.py --test
    python main.py --test --config config/11v11_grand.json
    python -m football_sma.experiments --episodes 30 --train-episodes 40
"""

from __future__ import annotations

import argparse
import sys

from .config import MODES, SimConfig
from .model import SoccerModel


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Football SMA - multi-agent football game")
    parser.add_argument("--mode", choices=MODES, default=None, help="agent mode")
    parser.add_argument("--seed", type=int, default=None, help="random seed")
    parser.add_argument("--max-ticks", type=int, default=None, help="ticks per match")
    parser.add_argument(
        "--config",
        default=None,
        help="JSON configuration file (players, speeds, field)",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="launch the legacy viewer and start a match immediately",
    )
    parser.add_argument(
        "--game",
        action="store_true",
        help="launch the full game (main menu)",
    )
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--ticks-per-frame", type=int, default=1)
    parser.add_argument("--learn", action="store_true", default=None, help="learn while running")
    parser.add_argument("--epsilon", type=float, default=None, help="exploration epsilon")
    parser.add_argument("--trace", action="store_true", default=None, help="write a JSONL trace")
    parser.add_argument("--no-auto-reset", action="store_true", help="do not restart after a match")
    parser.add_argument("--no-render-info", action="store_true")
    parser.add_argument("--experiments", action="store_true", help="run the experiment protocol")
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    parser.add_argument("--episodes", type=int, default=30, help="evaluation episodes per mode")
    parser.add_argument(
        "--train-episodes",
        type=int,
        default=40,
        help="hybrid training episodes",
    )
    parser.add_argument("--seed-start", type=int, default=0)
    parser.add_argument("--output", default="results")
    parser.add_argument("--collect", action="store_true", help="Mesa time series")
    parser.add_argument("--epsilon-start", type=float, default=0.5)
    parser.add_argument("--epsilon-min", type=float, default=0.05)
    parser.add_argument(
        "--q",
        default="results/q_hybrid.json",
        help="Q table to reload when no training is requested",
    )
    return parser.parse_args(argv)


def run_live(args: argparse.Namespace) -> None:
    from .viewer import Viewer

    cfg = SimConfig.from_json(args.config) if args.config else SimConfig()
    if args.mode is not None:
        cfg.mode = args.mode
    if args.seed is not None:
        cfg.seed = args.seed
    if args.max_ticks is not None:
        cfg.max_ticks = args.max_ticks
    if args.learn is not None:
        cfg.learn = args.learn
    if args.epsilon is not None:
        cfg.epsilon = args.epsilon
    if args.trace is not None:
        cfg.record_trace = args.trace
    if not cfg.learn:
        cfg.epsilon = 0.0

    model = SoccerModel(cfg)
    if args.seed is None:
        print(f"seed used: {cfg.seed}")

    viewer = Viewer(model)
    viewer.show_info = not args.no_render_info

    try:
        while viewer.running:
            viewer.handle_events()
            if viewer.reset_requested:
                model.reset_match(kickoff_team="Red", reset_stats=True, reset_score=True)
                viewer.reset_requested = False

            steps = 0
            if viewer.step_requested:
                steps = 1
                viewer.step_requested = False
            elif not viewer.paused:
                steps = max(1, args.ticks_per_frame)

            for _ in range(steps):
                if model.done:
                    if not args.no_auto_reset:
                        model.reset_match(
                            kickoff_team="Red", reset_stats=True, reset_score=True
                        )
                    else:
                        break
                model.step()

            viewer.draw()
            viewer.tick(args.fps)
    finally:
        if cfg.record_trace and model.trace:
            path = f"results/trace_{cfg.mode}_{cfg.seed}.jsonl"
            model.export_trace(path)
            print(f"trace written: {path}")
        viewer.close()


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if args.experiments:
        from .experiments import run_experiments

        run_experiments(args)
        return

    legacy = (
        args.test
        or args.config is not None
        or args.mode is not None
        or args.max_ticks is not None
        or args.trace
        or args.learn is not None
        or args.epsilon is not None
        or args.no_auto_reset
        or args.no_render_info
        or args.ticks_per_frame != 1
    )
    if legacy:
        run_live(args)
        return

    from .game.app import run_game

    run_game()


if __name__ == "__main__":  # pragma: no cover
    main(sys.argv[1:])
