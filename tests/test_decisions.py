from conftest import player

from football_sma import tactics


def _line_blocked(model):
    passer = player(model, "Red", "MID")
    receiver = player(model, "Red", "FWD")
    blocker = player(model, "Blue", "DEF")
    model.space.move_agent(passer, (400.0, 250.0))
    model.space.move_agent(receiver, (600.0, 250.0))
    model.space.move_agent(blocker, (500.0, 250.0))
    return passer, receiver, blocker


def test_blocked_pass_is_not_selected(factory):
    model = factory("bdi_plan")
    passer, receiver, _blocker = _line_blocked(model)
    options = {o.receiver.unique_id: o for o in tactics.pass_options(model, passer)}
    assert options[receiver.unique_id].blocked
    best = tactics.best_pass_option(model, passer)
    assert best is None or best.receiver is not receiver


def test_dribble_does_not_choose_forward_into_defender(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    opponent = player(model, "Blue", "DEF")
    model.space.move_agent(carrier, (400.0, 250.0))
    model.space.move_agent(opponent, (450.0, 250.0))
    for other in model.team_players["Blue"]:
        if other is not opponent:
            model.space.move_agent(other, (100.0, 400.0))

    options = {option.name: option for option in tactics.dribble_options(model, carrier)}
    assert options["FORWARD"].score < options["LEFT"].score
    best = tactics.best_dribble_option(model, carrier)
    assert best is not None
    assert best.name != "FORWARD"


def test_feint_is_available_against_front_defender(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    opponent = player(model, "Blue", "DEF")
    model.space.move_agent(carrier, (400.0, 250.0))
    model.space.move_agent(opponent, (445.0, 250.0))
    for other in model.team_players["Blue"]:
        if other is not opponent:
            model.space.move_agent(other, (100.0, 400.0))
    model.ball.attach_to(carrier)

    assert carrier.should_feint()
    carrier.execute(type("A", (), {"name": "FEINT", "target_pos": None})())
    assert carrier.feint_ticks > 0


def test_attacker_dribbles_when_lane_is_open(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "FWD")
    model.space.move_agent(carrier, (400.0, 250.0))
    model.ball.attach_to(carrier)
    for opponent in model.team_players["Blue"]:
        if opponent.role != "GK":
            model.space.move_agent(opponent, (100.0, 450.0))
    assert carrier.can_break_defense()
    carrier.intention = "SCORE"
    action = carrier.action_for_intention()
    assert action.name == "DRIBBLE"
