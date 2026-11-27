from conftest import player

from football_sma.behaviours import production_decision, reactive_layer


def test_subsumption_protects_ball_first(factory):
    model = factory("reactive")
    carrier = player(model, "Red", "MID")
    opponent = player(model, "Blue", "DEF")
    model.space.move_agent(opponent, (carrier.pos[0] + 14.0, carrier.pos[1]))
    carrier.revise_beliefs_from(carrier.perceive())
    assert carrier.pressure == "HIGH"
    action = reactive_layer(carrier)
    assert action is not None
    assert action.name == "PROTECT_BALL"


def test_subsumption_avoids_collision(factory):
    model = factory("reactive")
    runner = player(model, "Red", "DEF")
    mate = player(model, "Red", "DEF", slot=1)
    model.space.move_agent(mate, (runner.pos[0] + 14.0, runner.pos[1]))
    action = reactive_layer(runner)
    assert action is not None
    assert action.name == "AVOID_COLLISION"


def test_rule_conflict_priority_shoot_over_pass(factory):
    model = factory("reactive")
    carrier = player(model, "Red", "MID")
    mate = player(model, "Red", "FWD")
    model.space.move_agent(carrier, (model.cfg.width - 150.0, model.cfg.height / 2.0))
    model.space.move_agent(mate, (model.cfg.width - 250.0, model.cfg.height / 2.0 + 60.0))
    for opponent in model.team_players["Blue"]:
        model.space.move_agent(opponent, (80.0, 400.0))
    model.ball.owner = carrier
    carrier.beliefs.revise("pressure", "HIGH", "perception", model.match_tick, 1.0)

    action, rule = production_decision(carrier)
    assert action.name == "SHOOT"
    assert rule == "shoot_if_good"


def test_trace_contains_explainability_fields(factory):
    model = factory("reactive", record_trace=True, max_ticks=5)
    model.step()
    assert model.trace
    entry = model.trace[0]
    for key in (
        "tick",
        "agent_id",
        "team",
        "role",
        "state",
        "beliefs",
        "desires",
        "intention",
        "plan",
        "action",
        "module",
        "q_value",
        "reason",
    ):
        assert key in entry
