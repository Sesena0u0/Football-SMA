from football_sma.beliefs import BeliefBase


def test_more_confident_wins():
    base = BeliefBase()
    base.revise("ball", (40, 20), "perception", 10, 1.0)
    base.revise("ball", (35, 20), "agent:3", 11, 0.7)
    assert base.get("ball") == (40, 20)


def test_equal_confidence_most_recent_wins():
    base = BeliefBase()
    base.revise("ball", (40, 20), "perception", 10, 1.0)
    base.revise("ball", (35, 20), "agent:3", 11, 1.0)
    assert base.get("ball") == (35, 20)
    base.revise("ball", (30, 20), "agent:4", 9, 1.0)
    assert base.get("ball") == (35, 20)


def test_revision_counter_and_compact():
    base = BeliefBase()
    assert base.revise("x", 1, "self", 0, 1.0) is True
    assert base.revise("x", 1, "self", 1, 1.0) is False
    assert base.revise("x", 2, "self", 2, 1.0) is True
    assert base.revision_count == 2
    assert base.compact()["x"] == 2


def test_contradiction_scenario():
    """Scenario B: Reliable perception vs old message."""
    base = BeliefBase()
    base.revise("ball_position", (40, 20), "perception", 8, 1.0)
    base.revise("ball_position", (35, 20), "agent:7", 4, 0.7)
    assert base.get("ball_position") == (40, 20)

    # If the source of the message becomes more reliable, it wins.
    base.revise("ball_position", (35, 20), "agent:7", 12, 1.0)
    assert base.get("ball_position") == (35, 20)
