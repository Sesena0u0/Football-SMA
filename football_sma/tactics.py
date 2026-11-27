"""Évaluation tactique « façon jeu de football ».

Ce module ajoute une couche d'analyse avant la décision :

- qualité d'un tir (distance, angle, gardien, défenseurs dans le cône) ;
- qualité de chaque option de passe (ligne de passe, ouverture du receveur,
  progression, risque d'interception) ;
- qualité d'un dribble (espace devant, pression, bord du terrain) ;
- placements collectifs de soutien, pressing et marquage.

Il ne décide pas à la place de l'agent : il fournit des scores interprétables
que le BDI, les règles de production, la planification et le Q-learning utilisent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .agents import PlayerAgent
    from .model import SoccerModel


# ------------------------------------------------------------------ outils
def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def point_segment_distance(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> tuple[float, float]:
    """Distance d'un point à un segment et paramètre de projection (0..1)."""
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length_sq = dx * dx + dy * dy
    if length_sq < 1e-9:
        return distance(point, start), 0.0
    t = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_sq
    t_clamped = clamp(t, 0.0, 1.0)
    projection = (start[0] + t_clamped * dx, start[1] + t_clamped * dy)
    return distance(point, projection), t_clamped


# ------------------------------------------------------------------ tir
@dataclass(frozen=True)
class ShotQuality:
    xg: float
    distance: float
    angle_deg: float
    defenders_in_cone: int
    clear: bool
    gk_factor: float


def shot_quality(model: "SoccerModel", shooter: "PlayerAgent") -> ShotQuality:
    """Proxy pédagogique de xG, sans prétendre à un vrai modèle statistique."""
    cfg = model.cfg
    goal = (cfg.opponent_goal_x(shooter.team), cfg.height / 2.0)
    dist = distance(shooter.pos, goal)

    # Angle sous lequel le joueur voit la cage.
    top = (goal[0], cfg.goal_top)
    bottom = (goal[0], cfg.goal_bottom)
    v1 = (top[0] - shooter.pos[0], top[1] - shooter.pos[1])
    v2 = (bottom[0] - shooter.pos[0], bottom[1] - shooter.pos[1])
    n1 = math.hypot(*v1) or 1.0
    n2 = math.hypot(*v2) or 1.0
    cos_angle = clamp((v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2), -1.0, 1.0)
    angle = math.acos(cos_angle)
    angle_factor = min(1.0, angle / 1.15)

    distance_factor = math.exp(-dist / 330.0)

    # Défenseurs dans le cône de tir (hors gardien).
    defenders = 0
    for opponent in model.players:
        if opponent.team == shooter.team or opponent.role == "GK":
            continue
        lateral, t = point_segment_distance(opponent.pos, shooter.pos, goal)
        if 0.04 < t < 0.98 and lateral < 34.0:
            defenders += 1
    block_factor = max(0.25, 1.0 - 0.22 * defenders)

    # Le gardien : centré = plus difficile ; décalé = plus facile.
    goalkeeper = next(
        (p for p in model.team_players[shooter.opponent_team] if p.role == "GK"),
        None,
    )
    if goalkeeper is not None:
        off_center = abs(goalkeeper.pos[1] - cfg.height / 2.0) / (cfg.goal_width / 2.0)
        gk_factor = 0.66 + 0.34 * clamp(off_center, 0.0, 1.0)
        lateral_gk, t_gk = point_segment_distance(goalkeeper.pos, shooter.pos, goal)
        if 0.05 < t_gk < 0.98 and lateral_gk < 30.0:
            gk_factor *= 0.82
    else:
        gk_factor = 1.0

    xg = 0.58 * distance_factor * angle_factor * block_factor * gk_factor
    if defenders >= 2:
        xg *= 0.72
    if dist > 380.0:
        xg *= 0.6

    # Finition et sang-froid du joueur.
    finishing = 0.88 + 0.12 * (shooter.attributes.finishing / 100.0)
    composure = 1.0 + 0.10 * ((shooter.attributes.composure - 50) / 100.0)
    if shooter.pressure == "HIGH":
        composure -= 0.12
    xg *= finishing * max(0.65, composure)

    return ShotQuality(
        xg=clamp(xg, 0.0, 0.75),
        distance=dist,
        angle_deg=math.degrees(angle),
        defenders_in_cone=defenders,
        clear=defenders == 0,
        gk_factor=gk_factor,
    )


# ------------------------------------------------------------------ passe
@dataclass(frozen=True)
class PassOption:
    receiver: "PlayerAgent"
    score: float
    lane_clearance: float
    distance: float
    progress: float
    receiver_open: float
    receiver_shot_quality: float
    safe: bool
    pass_type: str
    target_point: tuple[float, float]
    expected_completion: float
    blocked: bool = False


def pass_options(model: "SoccerModel", passer: "PlayerAgent") -> list[PassOption]:
    """Évalue toutes les cibles de passe possibles, de la meilleure à la pire."""
    options: list[PassOption] = []
    start = tuple(passer.pos)
    cfg = model.cfg

    for mate in model.team_players[passer.team]:
        if mate is passer:
            continue

        # Point d'anticipation : on vise légèrement devant le receveur.
        lead_dx = clamp(mate.pos[0] - mate.prev_pos[0], -12.0, 12.0)
        lead_dy = clamp(mate.pos[1] - mate.prev_pos[1], -12.0, 12.0)
        lead = (
            mate.pos[0] + lead_dx * 3.0,
            mate.pos[1] + lead_dy * 3.0,
        )
        pass_distance = distance(start, lead)

        lane_clearance = 999.0
        for opponent in model.players:
            if opponent.team == passer.team:
                continue
            lateral, t = point_segment_distance(opponent.pos, start, lead)
            if 0.06 < t < 0.94:
                lane_clearance = min(lane_clearance, lateral)
        if lane_clearance > 900.0:
            lane_clearance = 120.0

        _nearest, receiver_open = model.nearest_player(
            mate.pos, team=passer.opponent_team, exclude=mate
        )
        progress = mate.progress - passer.progress

        if pass_distance >= 260.0:
            pass_type = "long"
        elif progress > 0.08 and lane_clearance >= 25.0:
            pass_type = "through"
        elif progress < -0.03:
            pass_type = "back"
        elif abs(progress) <= 0.03:
            pass_type = "sideways"
        elif mate.progress > 0.64 and abs(mate.pos[1] - cfg.height / 2.0) > 90.0:
            pass_type = "cross"
        else:
            pass_type = "short"

        lane_score = clamp(lane_clearance / 42.0, 0.0, 1.0)
        open_score = clamp(receiver_open / 75.0, 0.0, 1.0)
        progress_score = clamp(0.5 + progress * 2.5, 0.0, 1.0)
        distance_score = clamp(1.0 - abs(pass_distance - 130.0) / 330.0, 0.0, 1.0)
        mate_shot = mate.shot_quality().xg
        danger_bonus = clamp(mate_shot / 0.22, 0.0, 1.0)

        attrs = passer.attributes
        skill = (
            attrs.crossing
            if pass_type == "cross"
            else attrs.long_passing
            if pass_type in ("long", "through", "lofted")
            else attrs.short_passing
        )
        pressure_penalty = 0.12 if passer.pressure == "HIGH" else 0.0
        expected_completion = (
            0.28
            + 0.40 * lane_score
            + 0.14 * open_score
            + 0.20 * (skill / 100.0)
            - 0.18 * (pass_distance / 500.0)
            - pressure_penalty
        )
        expected_completion = clamp(expected_completion, 0.05, 0.97)
        blocked = lane_clearance < 15.5
        if blocked:
            expected_completion = min(expected_completion, 0.05)

        score = (
            0.28 * lane_score
            + 0.18 * open_score
            + 0.20 * progress_score
            + 0.08 * distance_score
            + 0.10 * danger_bonus
            + 0.16 * expected_completion
        )
        if mate.role == "GK":
            score -= 0.28
        if blocked:
            score -= 0.65
        if pass_distance < 25.0:
            score -= 0.15
        if pass_type in ("back", "sideways") and passer.pressure == "HIGH":
            score += 0.05

        # Anti-répétition : éviter de renvoyer systématiquement au même joueur.
        recent_targets = list(getattr(passer, "recent_pass_targets", []))[-4:]
        if mate.unique_id in recent_targets:
            score -= 0.12
        recent_types = list(getattr(passer, "recent_pass_types", []))[-3:]
        if pass_type in recent_types and pass_type in ("short", "sideways", "back"):
            score -= 0.06
        pattern_penalty = getattr(model, "pass_pattern_penalty", None)
        if callable(pattern_penalty):
            score -= pattern_penalty(passer, mate, pass_type)

        # Quand le match s'éternise sans tir, l'équipe devient plus directe.
        urgency = float(getattr(model, "attack_urgency", 0.0))
        if urgency > 0.0:
            score += urgency * (0.12 * progress_score + 0.06 * danger_bonus)
            if pass_type in ("back", "sideways"):
                score -= urgency * 0.10

        options.append(
            PassOption(
                receiver=mate,
                score=clamp(score, 0.0, 1.0),
                lane_clearance=lane_clearance,
                distance=pass_distance,
                progress=progress,
                receiver_open=receiver_open,
                receiver_shot_quality=mate_shot,
                safe=lane_clearance >= 15.0,
                pass_type=pass_type,
                target_point=lead,
                expected_completion=expected_completion,
                blocked=blocked,
            )
        )

    options.sort(key=lambda option: option.score, reverse=True)
    return options


def best_pass_option(model: "SoccerModel", passer: "PlayerAgent") -> PassOption | None:
    options = [
        option for option in pass_options(model, passer) if not option.blocked
    ]
    return options[0] if options else None


@dataclass(frozen=True)
class DribbleOption:
    name: str
    target: tuple[float, float]
    score: float
    space: float
    progress: float


def _progress_of(model: "SoccerModel", team: str, x: float) -> float:
    own = model.cfg.own_goal_x(team)
    opp = model.cfg.opponent_goal_x(team)
    return clamp((x - own) / (opp - own), 0.0, 1.0)


def dribble_options(model: "SoccerModel", carrier: "PlayerAgent") -> list[DribbleOption]:
    """Évalue plusieurs directions de dribble, pas seulement « vers le but »."""
    cfg = model.cfg
    goal = (cfg.opponent_goal_x(carrier.team), cfg.height / 2.0)
    base_angle = math.atan2(goal[1] - carrier.pos[1], goal[0] - carrier.pos[0])
    offsets = (
        (0.0, "FORWARD"),
        (-0.55, "CUT_LEFT"),
        (0.55, "CUT_RIGHT"),
        (-1.05, "LEFT"),
        (1.05, "RIGHT"),
        (-2.0, "BACK_LEFT"),
        (2.0, "BACK_RIGHT"),
        (math.pi, "BACK"),
    )

    # Pression frontale : un défenseur dans le cône devant le porteur.
    front_pressure = 0.0
    for opponent in model.players:
        if opponent.team == carrier.team:
            continue
        lateral, t = point_segment_distance(
            opponent.pos,
            carrier.pos,
            (
                carrier.pos[0] + math.cos(base_angle) * 70.0,
                carrier.pos[1] + math.sin(base_angle) * 70.0,
            ),
        )
        if 0.05 < t < 1.0 and lateral < 32.0:
            front_pressure += 1.0
    front_pressure = min(2.0, front_pressure)

    options: list[DribbleOption] = []
    for offset, name in offsets:
        angle = base_angle + offset
        target = (
            carrier.pos[0] + math.cos(angle) * 82.0,
            carrier.pos[1] + math.sin(angle) * 82.0,
        )
        target = (
            clamp(target[0], carrier.radius, cfg.width - carrier.radius),
            clamp(target[1], carrier.radius, cfg.height - carrier.radius),
        )

        space = 999.0
        for opponent in model.players:
            if opponent.team == carrier.team:
                continue
            lateral, t = point_segment_distance(opponent.pos, carrier.pos, target)
            if 0.02 < t < 1.0:
                space = min(space, lateral)
        if space > 900.0:
            space = 80.0

        progress = _progress_of(model, carrier.team, target[0]) - carrier.progress
        forward = math.cos(offset)
        boundary = min(
            target[0], cfg.width - target[0], target[1], cfg.height - target[1]
        )
        score = (
            0.42 * clamp(space / 60.0, 0.0, 1.0)
            + 0.22 * clamp(0.5 + forward, 0.0, 1.0)
            + 0.22 * clamp(0.5 + progress * 3.0, 0.0, 1.0)
            + 0.14 * clamp(boundary / 70.0, 0.0, 1.0)
        )
        if offset == 0.0:
            score -= 0.18 * front_pressure
        else:
            score += 0.05 * front_pressure
        options.append(
            DribbleOption(
                name=name,
                target=target,
                score=clamp(score, 0.0, 1.0),
                space=space,
                progress=progress,
            )
        )

    options.sort(key=lambda option: option.score, reverse=True)
    return options


def best_dribble_option(model: "SoccerModel", carrier: "PlayerAgent") -> DribbleOption | None:
    options = dribble_options(model, carrier)
    return options[0] if options else None


# ---------------------------------------------------------------- dribble
def dribble_quality(model: "SoccerModel", carrier: "PlayerAgent") -> float:
    """Qualité de l'espace disponible pour progresser en dribble."""
    cfg = model.cfg
    goal = (cfg.opponent_goal_x(carrier.team), cfg.height / 2.0)
    dx = goal[0] - carrier.pos[0]
    dy = goal[1] - carrier.pos[1]
    norm = math.hypot(dx, dy) or 1.0
    ahead = (
        carrier.pos[0] + dx / norm * 85.0,
        carrier.pos[1] + dy / norm * 85.0,
    )

    space = 999.0
    for opponent in model.players:
        if opponent.team == carrier.team:
            continue
        lateral, t = point_segment_distance(opponent.pos, carrier.pos, ahead)
        if 0.02 < t < 1.0:
            space = min(space, lateral)
    if space > 900.0:
        space = 90.0

    _nearest, nearest_distance = model.nearest_player(
        carrier.pos, team=carrier.opponent_team, exclude=carrier
    )
    boundary = min(
        carrier.pos[0],
        cfg.width - carrier.pos[0],
        carrier.pos[1],
        cfg.height - carrier.pos[1],
    )
    return (
        0.55 * clamp(space / 55.0, 0.0, 1.0)
        + 0.25 * clamp(nearest_distance / 50.0, 0.0, 1.0)
        + 0.20 * clamp(boundary / 60.0, 0.0, 1.0)
    ) * (0.85 + 0.15 * (carrier.attributes.dribbling / 100.0))


# ------------------------------------------------------------ placements
def phase_of(model: "SoccerModel", agent: "PlayerAgent") -> str:
    """Phase collective : attaque, défense ou ballon libre."""
    owner = model.ball.owner
    if owner is None:
        return "loose"
    return "attack" if owner.team == agent.team else "defense"


def _progress(model: "SoccerModel", team: str, x: float) -> float:
    own = model.cfg.own_goal_x(team)
    opp = model.cfg.opponent_goal_x(team)
    return clamp((x - own) / (opp - own), 0.0, 1.0)


def _ensure_team_cache(model: "SoccerModel") -> None:
    tick = model.match_tick
    if getattr(model, "_team_cache_tick", -1) != tick:
        model._team_cache_tick = tick
        model._chaser_cache = {}
        model._pressing_cache = {}


def chaser_ids(model: "SoccerModel", team: str) -> set[int]:
    """Joueurs autorisés à chasser le ballon libre.

    Un seul joueur de champ normalement ; deux si le ballon est dans notre
    tiers défensif (urgence). Les autres gardent leur poste.
    """
    _ensure_team_cache(model)
    cached = model._chaser_cache.get(team)
    if cached is not None:
        return cached
    outfield = [p for p in model.team_players[team] if p.role != "GK"]
    if not outfield:
        model._chaser_cache[team] = set()
        return set()
    ball_progress = _progress(model, team, model.ball.pos[0])
    count = 2 if ball_progress < 0.34 else 1
    outfield.sort(key=lambda p: distance(p.pos, model.ball.pos))
    result = {p.unique_id for p in outfield[:count]}
    model._chaser_cache[team] = result
    return result


def role_position(agent: "PlayerAgent") -> tuple[float, float]:
    """Position cible en respectant le poste et la phase de jeu.

    Un défenseur peut monter quand l'équipe attaque, mais reste sous une limite ;
    en défense il redescend. Un attaquant ne descend pas s'enterrer dans sa
    surface : il reste haut pour conserver une menace.
    """
    model = agent.model
    cfg = model.cfg
    ball = model.ball.pos
    center_y = cfg.height / 2.0
    phase = phase_of(model, agent)

    if agent.role == "GK":
        x = agent.own_goal[0] + agent.attack_sign * 8.0
        y = center_y + (ball[1] - center_y) * 0.55
        return (
            clamp(x, agent.radius, cfg.width - agent.radius),
            clamp(y, cfg.goal_top + 12.0, cfg.goal_bottom - 12.0),
        )

    home_progress = _progress(model, agent.team, agent.home_pos[0])
    ball_progress = _progress(model, agent.team, ball[0])

    if phase == "attack":
        if agent.role == "DEF":
            target_progress = 0.45 * home_progress + 0.55 * ball_progress - 0.05
            low, high = 0.10, 0.46
        elif agent.role == "MID":
            target_progress = 0.25 * home_progress + 0.75 * ball_progress + 0.08
            low, high = 0.28, 0.75
        else:
            # L'attaquant propose une course vers la surface, pas rester
            # aligné avec le milieu.
            target_progress = 0.15 * home_progress + 0.85 * ball_progress + 0.28
            low, high = 0.68, 0.95
        home_weight = 0.72
    elif phase == "defense":
        if agent.role == "DEF":
            target_progress = min(home_progress, 0.30)
            low, high = 0.10, 0.32
        elif agent.role == "MID":
            target_progress = min(home_progress, 0.44)
            low, high = 0.22, 0.50
        else:
            target_progress = max(0.44, home_progress * 0.80)
            low, high = 0.40, 0.60
        home_weight = 0.58
    else:  # ballon libre : on garde la forme, le chasseur sort du bloc
        if agent.role == "DEF":
            target_progress = home_progress
            low, high = 0.12, 0.36
        elif agent.role == "MID":
            target_progress = home_progress
            low, high = 0.26, 0.56
        else:
            target_progress = home_progress
            low, high = 0.48, 0.72
        home_weight = 0.70

    target_progress = clamp(target_progress, low, high)

    if agent.role == "FWD" and not agent.has_ball:
        # Ligne du dernier défenseur, vue depuis notre propre but.
        last_defender = 0.0
        for opponent in model.team_players[agent.opponent_team]:
            if opponent.role == "GK":
                continue
            last_defender = max(
                last_defender, _progress(model, agent.team, opponent.pos[0])
            )
        # On reste juste derrière la ligne, avec une petite course possible
        # si le ballon est déjà devant.
        cap = (
            last_defender - 0.02
            if ball_progress <= last_defender
            else max(ball_progress + 0.12, last_defender - 0.02)
        )
        target_progress = min(target_progress, cap)

    x = agent.own_goal[0] + target_progress * (
        agent.opponent_goal[0] - agent.own_goal[0]
    )

    home_y = agent.home_pos[1]
    target_y = center_y + (home_y - center_y) * home_weight + (
        ball[1] - center_y
    ) * (1.0 - home_weight)
    if phase == "defense":
        target_y = center_y + (target_y - center_y) * 0.82  # bloc compact
    if agent.role == "FWD" and not agent.has_ball:
        # Moins de largeur : l'attaquant reste dans l'axe du but.
        target_y = center_y + (home_y - center_y) * 0.55 + (
            ball[1] - center_y
        ) * 0.20

    roam_x, roam_y = getattr(agent, "roam_offset", (0.0, 0.0))
    x += roam_x
    target_y += roam_y
    return (
        clamp(x, agent.radius, cfg.width - agent.radius),
        clamp(target_y, agent.radius, cfg.height - agent.radius),
    )


def pressing_player(
    model: "SoccerModel", team: str, exclude_gk: bool = True
) -> "PlayerAgent | None":
    """Joueur de champ le plus proche du ballon : responsable du pressing."""
    _ensure_team_cache(model)
    cached = model._pressing_cache.get(team)
    if cached is not None:
        return cached
    best = None
    best_distance = float("inf")
    for player in model.team_players[team]:
        if exclude_gk and player.role == "GK":
            continue
        d = distance(player.pos, model.ball.pos)
        if d < best_distance:
            best_distance = d
            best = player
    model._pressing_cache[team] = best
    return best


def support_point(agent: "PlayerAgent") -> tuple[float, float]:
    """Position de soutien selon le rôle, la largeur et l'espace libre."""
    model = agent.model
    target = agent.role_position()
    if phase_of(model, agent) != "attack":
        return target

    ball = model.ball.pos
    # Décalage latéral pour ne pas s'empiler sur le porteur.
    side = 1.0 if agent.home_pos[1] >= model.cfg.height / 2.0 else -1.0
    shifted = (target[0], target[1] + side * 35.0)
    for mate in model.team_players[agent.team]:
        if mate is agent:
            continue
        if distance(mate.pos, shifted) < 55.0:
            shifted = (shifted[0], shifted[1] + side * 45.0)
            break
    return (
        clamp(shifted[0], agent.radius, model.cfg.width - agent.radius),
        clamp(shifted[1], agent.radius, model.cfg.height - agent.radius),
    )


def defensive_point(agent: "PlayerAgent") -> tuple[float, float]:
    """Pressing, marquage ou repli en zone selon la situation collective."""
    model = agent.model
    cfg = model.cfg
    ball = model.ball.pos

    if agent.role == "GK":
        return agent.role_position()

    presser = pressing_player(model, agent.team)
    if presser is agent:
        own_goal = agent.own_goal
        dx = own_goal[0] - ball[0]
        dy = own_goal[1] - ball[1]
        norm = math.hypot(dx, dy) or 1.0
        target = (ball[0] + dx / norm * 14.0, ball[1] + dy / norm * 14.0)
        return (
            clamp(target[0], agent.radius, cfg.width - agent.radius),
            clamp(target[1], agent.radius, cfg.height - agent.radius),
        )

    # Les autres tiennent leur zone, avec un léger resserrement sur l'adversaire
    # le plus proche s'il est dans leur secteur.
    target = agent.role_position()
    nearest = None
    nearest_distance = float("inf")
    for opponent in model.team_players[agent.opponent_team]:
        if opponent.role == "GK":
            continue
        if opponent.progress > 0.62:
            continue
        d = distance(agent.pos, opponent.pos)
        if d < nearest_distance:
            nearest_distance = d
            nearest = opponent
    if nearest is not None and nearest_distance < 75.0:
        own_goal = agent.own_goal
        dx = own_goal[0] - nearest.pos[0]
        dy = own_goal[1] - nearest.pos[1]
        norm = math.hypot(dx, dy) or 1.0
        mark = (nearest.pos[0] + dx / norm * 20.0, nearest.pos[1] + dy / norm * 20.0)
        target = (0.75 * target[0] + 0.25 * mark[0], 0.75 * target[1] + 0.25 * mark[1])
    return (
        clamp(target[0], agent.radius, cfg.width - agent.radius),
        clamp(target[1], agent.radius, cfg.height - agent.radius),
    )


# ------------------------------------------------------------ synthèse
@dataclass(frozen=True)
class TacticalScores:
    shot: ShotQuality
    best_pass: PassOption | None
    dribble: float


def tactical_scores(model: "SoccerModel", carrier: "PlayerAgent") -> TacticalScores:
    return TacticalScores(
        shot=shot_quality(model, carrier),
        best_pass=best_pass_option(model, carrier),
        dribble=dribble_quality(model, carrier),
    )
