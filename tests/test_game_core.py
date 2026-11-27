"""Tests for the new game shell core: teams, formations, clock and sides."""

from __future__ import annotations

import copy

from football_sma.config import SimConfig
from football_sma.game.clock import MatchClock
from football_sma.game.formations import formations_for
from football_sma.game.lineup import new_lineup
from football_sma.game.session import (
    STATE_HALFTIME,
    STATE_PRE_KICKOFF,
    MatchSession,
    MatchSettings,
)
from football_sma.game.teams import load_teams


def test_ten_teams_with_fifteen_players():
    teams = load_teams()
    assert len(teams) == 10
    for team in teams:
        assert len(team.players) == 15
        assert len({player.player_id for player in team.players}) == 15
        assert len({player.number for player in team.players}) == 15
        assert any("GK" in player.positions for player in team.players)
        assert 40 <= team.overall <= 99


def test_formations_are_complete_for_every_format():
    for size in range(5, 12):
        options = formations_for(size)
        assert options
        for slots in options.values():
            assert len(slots) == size
            assert sum(1 for slot in slots if slot.role == "GK") == 1
            assert all(0.0 <= slot.x <= 1.0 and 0.0 <= slot.y <= 1.0 for slot in slots)


def test_auto_lineup_uses_each_player_once():
    team = load_teams()[0]
    lineup = new_lineup(team, 11, "4-3-3")
    assert len(lineup.starter_ids) == 11
    assert len(set(lineup.starter_ids)) == 11
    assert len(lineup.bench) == 4
    assert lineup.warnings() == []


def test_match_clock_halves_and_added_time():
    clock = MatchClock(half_minutes=4, added_first=90, added_second=120)
    assert clock.clock_text() == "00:00"
    for _ in range(clock.end_ticks):
        done = clock.tick()
    assert done
    assert clock.clock_text().startswith("46:")
    assert clock.added_text() != ""
    clock.start_second_half()
    assert clock.clock_text() == "45:00"


def test_switch_sides_flips_goals_and_players():
    cfg = SimConfig(width=800, height=500, players_per_team=5)
    cfg.sides_swapped = True
    assert cfg.own_goal_x("Red") == 800
    assert cfg.opponent_goal_x("Red") == 0
    assert cfg.attack_sign == {"Red": -1, "Blue": 1}


def test_halftime_switches_halves_before_whistle():
    teams = load_teams()
    home, away = teams[0], teams[1]
    home_lineup = new_lineup(home, 5, "2-2")
    away_lineup = new_lineup(away, 5, "2-2")
    session = MatchSession(
        MatchSettings(
            home,
            away,
            home_lineup,
            away_lineup,
            players_per_team=5,
            half_minutes=1,
            seed=1,
        )
    )
    session.start_kickoff()
    session.clock.half_ticks = session.clock.end_ticks - 1
    session.update(1 / 60)
    assert session.state == STATE_HALFTIME
    red_gk = session.model.team_players["Red"][0]
    assert red_gk.home_pos[0] < session.model.cfg.width / 2
    session.continue_halftime()
    assert session.state == STATE_PRE_KICKOFF
    assert session.model.cfg.sides_swapped
    assert red_gk.home_pos[0] > session.model.cfg.width / 2
    assert red_gk.attack_sign == -1


def test_custom_slot_positions_reach_the_model():
    team = load_teams()[0]
    lineup = new_lineup(team, 5, "2-2")
    lineup.set_slot_position(1, 0.13, 0.77)
    spec = lineup.to_specs()[1]
    assert spec.position == (0.13, 0.77)


def test_lineup_changes_are_queued_until_a_stoppage():
    import copy

    teams = load_teams()
    home, away = teams[0], teams[1]
    lineup = new_lineup(home, 5, "2-2")
    session = MatchSession(
        MatchSettings(
            home,
            away,
            lineup,
            new_lineup(away, 5, "2-2"),
            players_per_team=5,
            half_minutes=1,
            seed=2,
        )
    )
    session.state = "PAUSED"
    draft = copy.deepcopy(lineup)
    outgoing = draft.starter_ids[1]
    incoming = session.available_bench("Red")[0].player_id
    draft.starter_ids[1] = incoming
    draft.set_slot_position(1, 0.10, 0.80)
    assert session.queue_lineup("Red", draft) is None
    assert session.has_pending_lineup()
    assert session.current_agent("Red", incoming) is None
    session.apply_pending_lineup()
    assert not session.has_pending_lineup()
    assert session.settings.home_lineup.starter_ids[1] == incoming
    agent = session.current_agent("Red", incoming)
    assert agent is not None
    assert agent.home_pos == (80.0, 400.0)
    assert session.subs_used["Red"] == 1


def test_substitutions_can_be_queued_for_both_teams():
    teams = load_teams()
    home, away = teams[0], teams[1]
    home_lineup = new_lineup(home, 5, "2-2")
    away_lineup = new_lineup(away, 5, "2-2")
    session = MatchSession(
        MatchSettings(
            home,
            away,
            home_lineup,
            away_lineup,
            players_per_team=5,
            half_minutes=1,
            seed=3,
        )
    )
    session.state = "PAUSED"
    home_draft = copy.deepcopy(home_lineup)
    away_draft = copy.deepcopy(away_lineup)

    red_out = home_draft.starter_ids[1]
    red_in = session.available_bench("Red")[0].player_id
    home_draft.swap_players(red_out, red_in)

    blue_out = away_draft.starter_ids[1]
    blue_in = session.available_bench("Blue")[0].player_id
    away_draft.swap_players(blue_out, blue_in)

    assert session.queue_lineup("Red", home_draft) is None
    assert session.queue_lineup("Blue", away_draft) is None
    session.apply_pending_lineup()

    assert red_in in session.settings.home_lineup.starter_ids
    assert blue_in in session.settings.away_lineup.starter_ids
    assert session.subs_used == {"Red": 1, "Blue": 1}
    assert red_out in session.subbed_out["Red"]
    assert blue_out in session.subbed_out["Blue"]
    assert session.current_agent("Red", red_in) is not None
    assert session.current_agent("Blue", blue_in) is not None

