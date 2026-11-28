# Football SMA — Manager Mode

A playable football management game built on a **multi-agent system (SMA)** in
Python. Ten fictional clubs, 15-player squads, formations, substitutions, a live
match clock and a 2D pixel-art match engine. The whole 22-agent match runs in a
fast local Mesa loop; no server or external service is required.

![Match HUD](docs/screenshots/match_hud.png)

## Screenshots

| Main menu | Team selection |
|---|---|
| ![Main menu](docs/screenshots/main_menu.png) | ![Team selection](docs/screenshots/team_select.png) |

| Lineup editor | Substitutions |
|---|---|
| ![Lineup](docs/screenshots/lineup.png) | ![Substitutions](docs/screenshots/substitutions.png) |

| Goal celebration | Full time |
|---|---|
| ![Celebration](docs/screenshots/celebration.png) | ![Full time](docs/screenshots/full_time.png) |

## Features

- **10 fictional clubs**, 15 players each, with generated attributes, kits,
  badges, cities and stadium names.
- **5v5 to 11v11** match formats with dedicated formations.
- **Lineup management**: click or drag players, drag formation slots to change
  their real x/y position, select two players and press **SWITCH**.
- **In-match team management**: open the same lineup editor from the pause menu.
  Changes are queued and applied at the next goal or at half time.
- **Live broadcast HUD**: score, centered match clock, added time, possession,
  statistics, radar, event feed and animated LED boards.
- **Manual kick-off**: press `SPACE` or click to blow the whistle. The game also
  waits for you after every goal and at the start of the second half.
- **Half-time side switch**: teams change ends before the second half.
- **Goal celebrations**: the scorer jogs to the corner at normal speed, nearby
  teammates join, the ball reacts with the net, and the camera follows.
- **Dynamic net** with ball absorption and deformation.
- **Sound**: Pixabay crowd, goal, whistle and kick sounds. Tackle volume is intentionally low.

## Requirements

- Python **3.11+**
- Windows, Linux or macOS
- `pygame`, `mesa`, `numpy`, `matplotlib`

## Installation

```bash
git clone https://github.com/sesena0u0/footy.git
cd footy

python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

## Run the game

```bash
python main.py
```

This opens the **main menu**: choose two teams, configure the match, edit the
lineup and kick off.

### Legacy quick match

`--test` starts the original live viewer directly with a match already running:

```bash
python main.py --test
python main.py --test --config config/11v11_grand.json
```

The `config/` files are only used by the legacy quick-match mode and the
experiment scripts. The full game uses `teams/`.

## Controls

### Menus

| Input | Action |
|---|---|
| Mouse | Select, drag, click |
| `ESC` | Back |

### Match

| Input | Action |
|---|---|
| `SPACE` / click | Kick off, restart after a goal, skip celebration |
| `ESC` | Pause / resume |
| `TAB` | Match statistics |
| `C` | Toggle follow / full-field camera |
| `+` / `-` | Zoom |
| `F` | Simulation speed (1x / 2x / 4x) |

### Lineup

- Click a player, then click a pitch slot to select a pair.
- Press **SWITCH** to exchange two selected players.
- Drag a player row onto a slot.
- Drag a slot to move that position; the new x/y is used in the match.
- **AUTO** builds the best lineup for the current formation.

## Matches

- Half length is chosen in **real minutes**; the HUD shows the accelerated
  football clock (`00:00 → 45:00 → 90:00`).
- Stoppage time is added automatically.
- At half time, teams switch ends.
- Lineup and substitution changes made while paused are applied at the next
  goal or at half time.
- The match is a friendly; there is no tournament mode yet.

## Teams

Team files live in `teams/`:

```text
teams/
  bones.json
  vanta.json
  kestrels.json
  iron_reef.json
  onyx.json
  copper_lynx.json
  glacier.json
  ember.json
  kinetic.json
  solar_vipers.json
```

Each file has 15 players. See [`teams/README.md`](teams/README.md) for the JSON
schema. Add your own team by creating another file with the same structure.

## Project structure

```text
main.py                  Launcher
football_sma/
  model.py               Mesa model, ball physics, goals, statistics
  agents.py              Player agent, BDI, planning and hybrid decisions
  behaviours.py          Reactive layer
  beliefs.py             Belief base and revision
  planning.py            Symbolic planning (BFS)
  messages.py            Inter-agent communication
  learning.py            Tabular Q-learning
  tactics.py             Passing, dribbling, pressing and positioning
  goalkeeper.py          Goalkeeper states, dives and distribution
  kick.py                Attribute-driven pass and shot speed
  movement.py            Acceleration, deceleration and turn limits
  duels.py               Contacts, tackles and loose balls
  attributes.py          Player attributes
  sprites.py             Pixel-art sprite loading and recolouring
  viewer.py              Legacy live viewer
  game/                  Playable game shell (menus, lineup, match, sound)
teams/                   Ten fictional clubs
assets/                  Pixel art, fonts and sounds
docs/screenshots/        README screenshots
```

## Tests

```bash
python -m pytest -q
```

## License

MIT — see [`LICENSE`](LICENSE).

## Credits

- **Created by Sesena** — [github.com/sesena0u0](https://github.com/sesena0u0)
- Pixel art: *Retro Football Kit* — Leckie Pixel Studio (free sample)
- Sounds: Pixabay Content License
- Built with Python, [Mesa](https://mesa.readthedocs.io/) and
  [pygame](https://www.pygame.org/)
