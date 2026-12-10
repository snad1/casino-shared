"""Session box helpers: phases, room for the next bet, value parsing and config checks.

Cases ported from WolfBet's session box tests, plus the classic strategy numbering
(6 Delay Martingale, 7 Rule-Based) the other bots use.
"""

import pytest
from shared.core import session_box as sb

SAT = 1e-8
TARGET = 100 * SAT          # one session aims for 100 sats
CAP = 1500 * SAT            # four Martingale losses in a row: 100 + 200 + 400 + 800


# ── next_phase ────────────────────────────────────────────
@pytest.mark.parametrize("phase, profit, expected", [
    ("base", 0.0, "base"),
    ("base", -0.5, "recover"),
    ("base", -0.5 + SAT, "base"),
    ("recover", -SAT, "recover"),
    ("recover", 0.0, "base"),
    ("recover", 0.1, "base"),
    ("recover", 0.2, "press"),
    ("base", 0.2, "press"),
    ("press", 0.01, "press"),
    ("press", 0.0, "base"),
    ("press", -0.5, "recover"),
])
def test_next_phase_follows_session_profit(phase, profit, expected):
    assert sb.next_phase(phase, profit, 0.5, 0.2, 0.0) == expected


def test_next_phase_ignores_float_dust():
    assert sb.next_phase("recover", -1e-12, 0.5, None) == "base"
    assert sb.next_phase("base", 0.2 - 1e-12, None, 0.2) == "press"
    assert sb.next_phase("base", -0.5 + 1e-12, 0.5, None) == "recover"


def test_next_phase_stays_base_with_no_thresholds():
    for phase in ("base", "recover", "press"):
        assert sb.next_phase(phase, -9.0, None, None) == "base"
        assert sb.next_phase(phase, 9.0, None, None) == "base"


def test_press_holds_above_its_floor_only():
    assert sb.next_phase("press", 0.11, None, 0.2, 0.1) == "press"
    assert sb.next_phase("press", 0.1, None, 0.2, 0.1) == "base"


# ── room for the next bet ─────────────────────────────────
def test_loss_room_is_what_is_left_before_the_cap():
    assert sb.loss_room(-7.0, 15.0) == pytest.approx(8.0)
    assert sb.loss_room(2.0, 15.0) == pytest.approx(17.0)
    assert sb.loss_room(-20.0, 15.0) == 0.0
    assert sb.loss_room(-7.0, -15.0) == pytest.approx(8.0)


def test_loss_room_is_zero_without_a_usable_cap():
    assert sb.loss_room(0.0, None) == 0.0
    assert sb.loss_room(0.0, float("nan")) == 0.0
    assert sb.loss_room(0.0, float("inf")) == 0.0


def test_floor_room():
    assert sb.floor_room(2.0, 1.5) == pytest.approx(0.5)
    assert sb.floor_room(1.0, 1.5) == 0.0
    assert sb.floor_room(2.0, None) == float("inf")
    assert sb.floor_room(2.0, float("nan")) == 0.0


# ── value parsing ─────────────────────────────────────────
@pytest.mark.parametrize("raw", [None, "", "off", "none", "0", "OFF", "false"])
def test_parse_amount_off_values(raw):
    assert sb.parse_amount("x", raw) is None


def test_parse_amount_reads_numbers():
    assert sb.parse_amount("x", "0.000015") == pytest.approx(0.000015)
    assert sb.parse_amount("x", 2) == 2.0


@pytest.mark.parametrize("raw", ["nan", "inf", "-inf", "-1", "abc", "1e999"])
def test_parse_amount_refuses_bad_numbers(raw):
    with pytest.raises(ValueError) as err:
        sb.parse_amount("max_thing", raw)
    assert "max_thing" in str(err.value)


def test_parse_flag():
    assert sb.parse_flag("x", "on") is True
    assert sb.parse_flag("x", "YES") is True
    assert sb.parse_flag("x", True) is True
    assert sb.parse_flag("x", "off") is False
    assert sb.parse_flag("x", None) is False
    with pytest.raises(ValueError):
        sb.parse_flag("hard_cap", "maybe")


def test_parse_multiple():
    assert sb.parse_multiple("x", "25") == 25.0
    assert sb.parse_multiple("x", 1) == 1.0
    for raw in ("0.5", "0", "nan", "inf", "x"):
        with pytest.raises(ValueError):
            sb.parse_multiple("hybrid_press_bet", raw)


def test_parse_strategy_key_accepts_one_to_seven():
    assert sb.parse_strategy_key("x", "2") == "2"
    assert sb.parse_strategy_key("x", 5) == "5"
    for raw in ("8", "0", "paroli", ""):
        with pytest.raises(ValueError):
            sb.parse_strategy_key("hybrid_press_strategy", raw)


# ── config_errors ─────────────────────────────────────────
def _cfg(**over):
    cfg = {"base_bet": TARGET, "loss_mult": 2.0, "win_mult": 2.0, "max_profit": TARGET, "max_loss": CAP,
               "stop_on_balance": None, "recurring": True, "hard_cap": False, "restart_after_loss": False,
               "balance_goal": None, "hybrid_recover_at": None, "hybrid_recover_strategy": "2",
               "hybrid_recover_bet": 1.0, "hybrid_press_at": None, "hybrid_press_floor": 0.0,
               "hybrid_press_strategy": "5", "hybrid_press_bet": 1.0}
    cfg.update(over)
    return cfg


def test_config_errors_empty_when_nothing_is_switched_on():
    assert sb.config_errors(_cfg(max_loss=None, max_profit=None)) == []


@pytest.mark.parametrize("over", [
    {"hard_cap": True},
    {"hard_cap": True, "restart_after_loss": True, "stop_on_balance": 0.9},
    {"balance_goal": 1.1, "stop_on_balance": 0.9},
    {"base_bet": TARGET / 4, "max_loss": 1575 * SAT, "hybrid_press_at": TARGET / 4,
         "hybrid_press_strategy": "3"},
    {"base_bet": SAT, "max_loss": 1000 * SAT, "max_profit": 50 * SAT, "hybrid_recover_at": 100 * SAT,
         "hybrid_recover_bet": 25.0, "hybrid_press_at": 20 * SAT, "hybrid_press_bet": 10.0},
])
def test_config_errors_accepts_usable_setups(over):
    assert sb.config_errors(_cfg(**over)) == []


@pytest.mark.parametrize("over, names", [
    ({"hard_cap": True, "max_loss": None}, ["hard_cap needs max_loss"]),
    ({"hard_cap": True, "max_loss": float("nan")}, ["hard_cap needs max_loss"]),
    ({"hybrid_press_at": TARGET / 4, "base_bet": TARGET / 4, "max_loss": None},
     ["hybrid phases need max_loss"]),
    ({"hard_cap": True, "base_bet": CAP * 2}, ["base_bet", "first bet does not fit"]),
    ({"hard_cap": True, "restart_after_loss": True, "stop_on_balance": 0.9, "recurring": False},
     ["restart_after_loss needs recurring=on"]),
    ({"restart_after_loss": True, "stop_on_balance": 0.9}, ["restart_after_loss needs hard_cap=on"]),
    ({"hard_cap": True, "restart_after_loss": True}, ["restart_after_loss needs stop_on_balance"]),
    ({"balance_goal": 0.8, "stop_on_balance": 0.9}, ["balance_goal", "above stop_on_balance"]),
    ({"balance_goal": float("inf")}, ["balance_goal must be a positive number"]),
    ({"hybrid_recover_at": CAP}, ["hybrid_recover_at", "below max_loss"]),
    ({"hybrid_recover_at": CAP / 2, "hybrid_recover_bet": 100.0},
     ["hybrid_recover_bet", "does not fit"]),
    ({"hybrid_recover_at": CAP / 2, "hybrid_recover_strategy": "8"},
     ["hybrid_recover_strategy must be a strategy key 1-7"]),
    ({"hybrid_recover_at": CAP / 2, "loss_mult": 1.0},
     ["hybrid_recover_strategy", "needs loss_mult above 1"]),
    ({"hybrid_recover_at": CAP / 2, "hybrid_recover_bet": 0.5}, ["hybrid_recover_bet must be 1 or more"]),
    ({"base_bet": SAT, "hybrid_press_at": 20 * SAT, "hybrid_press_floor": 20 * SAT},
     ["hybrid_press_floor", "below hybrid_press_at"]),
    ({"base_bet": SAT, "hybrid_press_at": TARGET}, ["hybrid_press_at", "below max_profit"]),
    ({"base_bet": SAT, "hybrid_press_at": 20 * SAT, "win_mult": 1.0},
     ["hybrid_press_strategy", "needs win_mult above 1"]),
    ({"base_bet": SAT, "hybrid_press_at": 20 * SAT, "hybrid_press_strategy": "9"},
     ["hybrid_press_strategy must be a strategy key 1-7"]),
    ({"base_bet": SAT, "hybrid_press_at": 20 * SAT, "hybrid_press_floor": "x"},
     ["hybrid_press_floor must be zero or a positive number"]),
])
def test_config_errors_name_the_setting(over, names):
    text = " | ".join(sb.config_errors(_cfg(**over)))
    for name in names:
        assert name in text


# ── classic numbering: 6 Delay Martingale, 7 Rule-Based ──
def test_classic_keys_accept_one_to_six_only():
    assert sb.parse_strategy_key("x", "6", sb.CLASSIC_PHASE_KEYS) == "6"
    with pytest.raises(ValueError) as err:
        sb.parse_strategy_key("hybrid_recover_strategy", "7", sb.CLASSIC_PHASE_KEYS)
    assert "1-6" in str(err.value)


def test_classic_delay_martingale_needs_loss_mult():
    cfg = _cfg(hybrid_recover_at=CAP / 2, hybrid_recover_strategy="6", loss_mult=1.0)
    assert "needs loss_mult above 1" in " | ".join(sb.config_errors(cfg, sb.CLASSIC_PHASE_KEYS))
    assert sb.config_errors(_cfg(hybrid_recover_at=CAP / 2, hybrid_recover_strategy="6"),
                            sb.CLASSIC_PHASE_KEYS) == []


def test_classic_refuses_rule_based_as_a_phase():
    cfg = _cfg(hybrid_recover_at=CAP / 2, hybrid_recover_strategy="7")
    assert "strategy key 1-6" in " | ".join(sb.config_errors(cfg, sb.CLASSIC_PHASE_KEYS))
