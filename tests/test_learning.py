import random

from football_sma.learning import QLearner


def test_q_update_uses_bellman_equation():
    learner = QLearner(["PASS"], alpha=0.5, gamma=0.9)
    learner.update("s", "PASS", 10.0, "s2")
    assert learner.value("s", "PASS") == 5.0

    learner.q[("s2", "PASS")] = 4.0
    learner.update("s", "PASS", 1.0, "s2")
    expected = 5.0 + 0.5 * (1.0 + 0.9 * 4.0 - 5.0)
    assert learner.value("s", "PASS") == expected


def test_greedy_policy_after_learning():
    learner = QLearner(["PASS", "DRIBBLE", "SHOOT"], epsilon=0.0)
    learner.q[("s", "SHOOT")] = 12.0
    assert learner.choose("s") == "SHOOT"


def test_exploration_visits_several_actions():
    learner = QLearner(["PASS", "DRIBBLE", "SHOOT"], epsilon=1.0)
    rng = random.Random(0)
    chosen = {learner.choose_from("s", ["PASS", "DRIBBLE", "SHOOT"], rng) for _ in range(80)}
    assert len(chosen) == 3


def test_choose_from_respects_available_actions():
    learner = QLearner(["PASS", "DRIBBLE", "SHOOT"], epsilon=0.0)
    learner.q[("s", "SHOOT")] = 100.0
    chosen = learner.choose_from("s", ["PASS", "DRIBBLE"], random.Random(1))
    assert chosen in ("PASS", "DRIBBLE")


def test_epsilon_decay():
    learner = QLearner(["PASS"], epsilon=0.5)
    learner.decay_epsilon(0.5, minimum=0.05)
    assert learner.epsilon == 0.25
    learner.set_epsilon(0.01)
    assert learner.epsilon == 0.01
