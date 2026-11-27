from conftest import player

from football_sma import tactics


def test_shot_quality_decreases_with_distance(factory):
    model = factory("reactive")
    shooter = player(model, "Red", "FWD")
    for opponent in model.team_players["Blue"]:
        if opponent.role != "GK":
            model.space.move_agent(opponent, (100.0, 100.0))

    model.space.move_agent(shooter, (700.0, model.cfg.height / 2))
    close = tactics.shot_quality(model, shooter).xg
    model.space.move_agent(shooter, (330.0, model.cfg.height / 2))
    far = tactics.shot_quality(model, shooter).xg
    assert close > far


def test_shot_quality_drops_with_blocker(factory):
    model = factory("reactive")
    shooter = player(model, "Red", "FWD")
    for opponent in model.team_players["Blue"]:
        if opponent.role != "GK":
            model.space.move_agent(opponent, (100.0, 100.0))
    model.space.move_agent(shooter, (680.0, model.cfg.height / 2))
    clear = tactics.shot_quality(model, shooter).xg

    blocker = player(model, "Blue", "DEF")
    model.space.move_agent(blocker, (740.0, model.cfg.height / 2))
    blocked = tactics.shot_quality(model, shooter)
    assert blocked.defenders_in_cone >= 1
    assert blocked.xg < clear


def test_pass_options_prefer_open_progressive_teammate(factory):
    model = factory("reactive")
    passer = player(model, "Red", "MID")
    forward = player(model, "Red", "FWD")
    defender = player(model, "Red", "DEF")
    model.space.move_agent(passer, (400.0, 250.0))
    model.space.move_agent(forward, (610.0, 210.0))
    model.space.move_agent(defender, (300.0, 300.0))

    # Le défenseur est marqué, l'attaquant est libre et devant.
    for index, opponent in enumerate(model.team_players["Blue"]):
        if opponent.role == "GK":
            model.space.move_agent(opponent, (780.0, 250.0))
        elif index % 2 == 0:
            model.space.move_agent(opponent, (295.0, 300.0))
        else:
            model.space.move_agent(opponent, (150.0, 400.0))

    options = {option.receiver.unique_id: option for option in tactics.pass_options(model, passer)}
    assert forward.unique_id in options
    assert defender.unique_id in options
    assert options[forward.unique_id].score > options[defender.unique_id].score
    assert options[forward.unique_id].progress > 0


def test_dribble_quality_drops_with_defender_ahead(factory):
    model = factory("reactive")
    carrier = player(model, "Red", "MID")
    model.space.move_agent(carrier, (400.0, 250.0))
    for opponent in model.team_players["Blue"]:
        model.space.move_agent(opponent, (100.0, 100.0))
    free = tactics.dribble_quality(model, carrier)

    blocker = player(model, "Blue", "DEF")
    model.space.move_agent(blocker, (445.0, 250.0))
    blocked = tactics.dribble_quality(model, carrier)
    assert blocked < free


def test_tackle_does_not_teleport_ball(factory):
    model = factory("reactive")
    owner = player(model, "Red", "MID")
    tackler = player(model, "Blue", "DEF")
    model.space.move_agent(owner, (400.0, 250.0))
    model.space.move_agent(tackler, (415.0, 250.0))
    model.ball.attach_to(owner)

    model._resolve_tackles()
    assert model.stats["duels"] == 1
    assert model.ball.owner is not tackler
    if model.ball.owner is None:
        assert model.ball.loose_lock > 0
        assert model.ball.last_touch is tackler


def test_team_positions_are_in_bounds(factory):
    model = factory("reactive")
    for player_agent in model.players:
        support = tactics.support_point(player_agent)
        defensive = tactics.defensive_point(player_agent)
        for x, y in (support, defensive):
            assert 0 <= x <= model.cfg.width
            assert 0 <= y <= model.cfg.height
    presser = tactics.pressing_player(model, "Red")
    assert presser is not None and presser.role != "GK"
