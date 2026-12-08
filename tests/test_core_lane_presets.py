"""Presets: named lane settings that any lane, lane 1 included, runs from.

A lane's config is Base, then its preset, then its own overrides, then the bet split.
"""

import pytest
from shared.core.lanes import (
    PRESET_NAME_HELP,
    account_lanes,
    lane_account,
    lane_config,
    lane_preset,
    lane_registry,
    lane_source,
    preset_block,
    preset_users,
    registry_block,
    split_registry_pairs,
)

FORBIDDEN = {"api_key", "purge_days"}

CFG = {
    "base_bet": 0.00000001, "loss_mult": 1.26, "game": "dice-auto", "currency": "usdt",
    "presets": {
        "dice-2gale": {"base_bet": 0.00000002, "loss_mult": 1.5, "key_ref": "snad"},
        "limbo-lakai": {"game": "limbo-auto", "key_ref": "lakai", "purge_days": 3},
        "Bad Name": {"base_bet": 1},
        "broken": "not a dict",
    },
    "lanes": {"split": "none", "items": {
        "1": {"name": "Lane 1", "preset": "dice-2gale"},
        "8": {"name": "Lane 8", "preset": "limbo-lakai"},
        "12": {"name": "Lane 12", "preset": "dice-2gale", "overrides": {"game": "limbo-auto"}},
        "13": {"name": "Lane 13", "preset": "gone"},
    }},
}


def test_only_well_formed_presets_are_read():
    assert sorted(preset_block(CFG)) == ["dice-2gale", "limbo-lakai"]
    assert preset_block({}) == preset_block({"presets": []}) == {}


def test_the_registry_keeps_a_lane_preset():
    reg = lane_registry(CFG)
    assert (reg[1]["preset"], reg[8]["preset"], reg[13]["preset"]) == ("dice-2gale", "limbo-lakai", "gone")
    assert lane_registry({"lanes": registry_block(CFG, reg, 14)}) == reg


def test_a_lane_runs_from_its_preset_then_its_own_overrides():
    assert lane_config(CFG, 1, FORBIDDEN)[0]["base_bet"] == 0.00000002
    lane12 = lane_config(CFG, 12, FORBIDDEN)[0]
    assert (lane12["base_bet"], lane12["loss_mult"], lane12["game"]) == (0.00000002, 1.5, "limbo-auto")
    assert lane_source(CFG, 12, FORBIDDEN) == {"base_bet": 0.00000002, "loss_mult": 1.5,
                                               "key_ref": "snad", "game": "limbo-auto"}


def test_lane_1_own_values_go_on_top_of_its_preset():
    cfg = {**CFG, "lanes": {"items": {"1": {"name": "Lane 1", "preset": "dice-2gale",
                                            "overrides": {"base_bet": 0.00000258, "purge_days": 1}}}}}
    lane1 = lane_config(cfg, 1, FORBIDDEN)[0]
    assert (lane1["base_bet"], lane1["loss_mult"]) == (0.00000258, 1.5)
    assert "purge_days" not in lane_source(cfg, 1, FORBIDDEN)
    assert split_registry_pairs(["lane1.base_bet=0.00000258"], presets=True)[1] == {
        1: ["base_bet=0.00000258"]}


def test_keys_no_lane_may_set_are_ignored_in_a_preset():
    assert "purge_days" not in lane_source(CFG, 8, FORBIDDEN)
    assert "purge_days" not in lane_config(CFG, 8, FORBIDDEN)[0]


def test_a_missing_preset_falls_back_to_base():
    assert lane_preset(CFG, 13) is None
    assert lane_config(CFG, 13, FORBIDDEN)[0]["base_bet"] == 0.00000001


def test_the_preset_key_decides_the_account():
    assert lane_account(CFG, 1, FORBIDDEN, "default")[0] == "snad"
    assert lane_account(CFG, 8, FORBIDDEN, "default")[0] == "lakai"
    assert lane_account(CFG, 13, FORBIDDEN, "default")[0] == "default"


def test_a_preset_base_bet_is_never_split():
    cfg = {**CFG, "lanes": {**CFG["lanes"], "split": "bet"}}
    assert account_lanes(cfg, 1, FORBIDDEN) == 2
    assert lane_config(cfg, 1, FORBIDDEN)[0]["base_bet"] == 0.00000002


def test_preset_users_lists_every_lane_on_it():
    assert preset_users(CFG, "dice-2gale") == [1, 12]
    assert preset_users(CFG, "nobody") == []


def test_preset_pairs_are_split_out():
    base, per_lane, block = split_registry_pairs([
        "preset.dice-2gale.base_bet=0.00000002", "preset.dice-2gale.loss_mult=default",
        "preset.old=delete", "lane1.preset=dice-2gale", "lane12.preset=default",
        "lane8.max_wins=3", "base_bet=0.1"], presets=True)
    assert base == ["base_bet=0.1"]
    assert block == {"presets": {"dice-2gale": ["base_bet=0.00000002", "loss_mult=default"],
                                 "old": "delete"}}
    assert per_lane == {1: ["preset=dice-2gale"], 12: ["preset=default"], 8: ["max_wins=3"]}


@pytest.mark.parametrize("pair, message", [
    ("preset.Bad Name.base_bet=1", PRESET_NAME_HELP),
    ("preset.-x.base_bet=1", PRESET_NAME_HELP),
    ("lane2.preset=Bad Name", PRESET_NAME_HELP),
    ("preset.x=1", "takes only delete"),
    ("preset.x.preset=y", "can't be part of a preset"),
    ("preset.x.name=y", "can't be part of a preset"),
])
def test_bad_preset_pairs_are_refused(pair, message):
    with pytest.raises(ValueError, match=message):
        split_registry_pairs([pair], presets=True)


def test_changing_and_deleting_one_preset_at_once_is_refused():
    with pytest.raises(ValueError, match="both changed and deleted"):
        split_registry_pairs(["preset.x=delete", "preset.x.base_bet=1"], presets=True)


def test_a_bot_without_presets_leaves_them_to_its_own_parser():
    base, per_lane, block = split_registry_pairs(["preset.x.base_bet=1", "lane2.preset=x"])
    assert base == ["preset.x.base_bet=1"] and per_lane == {2: ["preset=x"]} and block == {}
    assert split_registry_pairs(["lane1.preset=x"])[1] == {1: ["preset=x"]}
