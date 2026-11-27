from conftest import player


def test_carrier_desires(factory):
    model = factory("bdi")
    carrier = player(model, "Red", "MID")
    assert carrier.has_ball
    desires = carrier.generate_desires()
    assert {"SCORE", "KEEP_POSSESSION", "PROGRESS"} <= set(desires)


def test_desire_not_retained_as_intention(factory):
    model = factory("bdi")
    carrier = player(model, "Red", "MID")
    carrier.intention = None
    carrier.desires = carrier.generate_desires()
    intention = carrier.select_intention()
    # Au coup d'envoi, SCORE a une utilité supérieure à PROGRESS.
    assert intention == "SCORE"
    assert "PROGRESS" in carrier.desires
    assert carrier.intention != "PROGRESS"


def test_intention_abandoned_when_impossible(factory):
    model = factory("bdi")
    carrier = player(model, "Red", "MID")
    opponent = player(model, "Blue", "MID")
    carrier.intention = "SCORE"
    model.ball.owner = opponent
    before = model.stats["intentions_abandoned"]
    new_intention = carrier.select_intention()
    assert model.stats["intentions_abandoned"] == before + 1
    assert new_intention != "SCORE"


def test_intention_achieved_when_advanced(factory):
    model = factory("bdi")
    carrier = player(model, "Red", "MID")
    carrier.intention = "PROGRESS"
    model.space.move_agent(carrier, (model.cfg.width * 0.8, model.cfg.height / 2))
    assert carrier.intention_achieved()


def test_beliefs_are_revised_from_perception(factory):
    model = factory("bdi")
    carrier = player(model, "Red", "MID")
    changes = carrier.revise_beliefs_from(carrier.perceive())
    assert changes >= 0
    assert carrier.beliefs.get("ball_owner_id") == carrier.unique_id
    assert carrier.beliefs.get("pressure") in ("LOW", "HIGH")
