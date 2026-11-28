from football_sma.planning import (
    ACTIONS,
    ACTIONS_BY_NAME,
    BALL_ADVANCED,
    BALL_MIDDLE,
    HAS_BALL,
    MATE_FREE,
    PASS_FORWARD,
    SHOT_CREATED,
    PlannedAction,
    applicable,
    apply_action,
    bfs_plan,
    detect_conflicts,
    plan_for_intention,
    resolve_conflicts,
)


def test_bfs_finds_shot_plan():
    state = frozenset({HAS_BALL, BALL_MIDDLE, MATE_FREE})
    plan = bfs_plan(state, lambda s: SHOT_CREATED in s, ACTIONS)
    assert plan is not None
    assert plan[-1] == "SHOOT"
    assert len(plan) >= 2


def test_plan_respects_preconditions_and_reaches_goal():
    state = frozenset({HAS_BALL, BALL_MIDDLE, MATE_FREE})
    plan = plan_for_intention("SCORE", state)
    assert plan
    current = state
    for name in plan:
        action = ACTIONS_BY_NAME[name]
        assert applicable(action, current)
        current = apply_action(action, current)
    assert SHOT_CREATED in current


def test_progress_plan_is_short():
    state = frozenset({HAS_BALL, BALL_MIDDLE, MATE_FREE})
    plan = plan_for_intention("PROGRESS", state)
    assert plan == ["DRIBBLE_FORWARD"]


def test_invalid_constraint_blocks_pass():
    # The teammate is no longer free: PASS_FORWARD is no longer applicable.
    state = frozenset({HAS_BALL, BALL_MIDDLE})
    assert not applicable(PASS_FORWARD, state)


def test_conflict_detection_and_resolution():
    first = PlannedAction(actor_id=1, name="PASS", target_id=2, earliest_tick=5)
    second = PlannedAction(actor_id=3, name="PASS", target_id=2, earliest_tick=5)
    conflicts = detect_conflicts([first, second])
    assert conflicts
    assert conflicts[0].reason == "same_target"

    resolved = resolve_conflicts([first, second])
    assert len(resolved) == 2
    assert len({(action.actor_id, action.earliest_tick) for action in resolved}) == 2
    assert resolved[1].earliest_tick == 6


def test_same_actor_conflict():
    first = PlannedAction(actor_id=1, name="PASS", earliest_tick=3)
    second = PlannedAction(actor_id=1, name="SHOOT", earliest_tick=3)
    reasons = {conflict.reason for conflict in detect_conflicts([first, second])}
    assert "same_actor" in reasons
