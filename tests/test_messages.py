from conftest import player

from football_sma.messages import CONFIRM, INFORM, REQUEST, Message


def test_bus_delivers_next_tick(factory):
    model = factory("hybrid")
    sender = player(model, "Red", "MID")
    receiver = player(model, "Red", "FWD")
    model.bus.send(
        Message(sender.unique_id, receiver.unique_id, INFORM, "test", {"value": 1}, 0)
    )
    assert model.bus.deliver(model.players) == 1
    assert len(receiver.inbox) == 1
    assert receiver.inbox[0].content == "test"


def test_broadcast_goes_to_teammates_only(factory):
    model = factory("hybrid")
    sender = player(model, "Red", "MID")
    model.bus.send(Message(sender.unique_id, None, INFORM, "all", {}, 0))
    model.bus.deliver(model.players)
    assert all(len(p.inbox) == 1 for p in model.team_players["Red"] if p is not sender)
    assert all(len(p.inbox) == 0 for p in model.team_players["Blue"])


def test_inform_revises_a_belief(factory):
    model = factory("hybrid")
    receiver = player(model, "Red", "FWD")
    sender = player(model, "Red", "MID")
    receiver.inbox.append(
        Message(
            sender.unique_id,
            receiver.unique_id,
            INFORM,
            "zone_right_free",
            {"value": "FREE", "confidence": 0.7},
            model.match_tick,
        )
    )
    receiver.process_messages()
    assert receiver.beliefs.get("zone_right_free") == "FREE"


def test_request_refused_under_pressure(factory):
    model = factory("hybrid")
    carrier = player(model, "Red", "MID")
    target = player(model, "Red", "FWD")
    target.beliefs.revise("pressure", "HIGH", "perception", model.match_tick, 1.0)
    target.inbox.append(
        Message(carrier.unique_id, target.unique_id, REQUEST, "RUN_INTO_SPACE", {}, 0)
    )
    target.process_messages()
    assert target.pending_requests == []
    assert target.confirmed_for is None
    assert model.bus.pending == []


def test_request_accepted_and_confirmed(factory):
    model = factory("hybrid")
    carrier = player(model, "Red", "MID")
    target = player(model, "Red", "FWD")
    target.beliefs.revise("pressure", "LOW", "perception", model.match_tick, 1.0)
    target.inbox.append(
        Message(carrier.unique_id, target.unique_id, REQUEST, "RUN_INTO_SPACE", {}, 0)
    )
    target.process_messages()
    assert len(target.pending_requests) == 1
    assert target.confirmed_for == carrier.unique_id
    assert any(message.performative == CONFIRM for message in model.bus.pending)


def test_confirm_creates_commitment(factory):
    model = factory("hybrid")
    carrier = player(model, "Red", "MID")
    mate = player(model, "Red", "FWD")
    carrier.inbox.append(
        Message(mate.unique_id, carrier.unique_id, CONFIRM, "RUN_INTO_SPACE", {}, 0)
    )
    carrier.process_messages()
    assert carrier.pass_confirmed_by == mate.unique_id


def test_inform_invalidates_plan(factory):
    model = factory("hybrid")
    carrier = player(model, "Red", "MID")
    mate = player(model, "Red", "FWD")
    carrier.pass_confirmed_by = mate.unique_id
    carrier.current_plan = ["PASS_FORWARD", "SHOOT"]
    carrier.plan_computed_for = "SCORE"
    carrier.inbox.append(
        Message(mate.unique_id, carrier.unique_id, INFORM, "I_AM_MARKED", {}, 0)
    )
    carrier.process_messages()
    assert carrier.current_plan == []
    assert carrier.pass_confirmed_by is None
    assert model.stats["plans_invalidated"] == 1
