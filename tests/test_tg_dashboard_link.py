"""Tests for shared/tg/dashboard_link.py: the token matches the dashboard's contract.

`fixtures/tg_login_v1/` is a copy of `casino-dashboard/contracts/fixtures/tg_login_v1/`.
"""

import base64
import hashlib
import json
import os

import pytest
from shared.tg import dashboard_link

_GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "tg_login_v1")
SECRET = "test-dashboard-link-0123456789abcdefXYZ-q8"


def _golden():
    with open(os.path.join(_GOLDEN, "token.json")) as f:
        return json.load(f)


def test_fixture_copies_match_the_contract_checksums():
    with open(os.path.join(_GOLDEN, "SHA256SUMS")) as f:
        for line in f:
            digest, name = line.split()
            with open(os.path.join(_GOLDEN, name), "rb") as fixture:
                assert hashlib.sha256(fixture.read()).hexdigest() == digest, name


def test_the_signer_reproduces_the_golden_token():
    case = _golden()
    assert dashboard_link.sign(case["secret"], case["uid"], case["id"], case["exp"]) == case["token"]


def test_a_link_carries_the_token_in_the_fragment_and_expires_in_five_minutes():
    url = dashboard_link.login_url("https://dash.example.com/", SECRET, 42, now=1000)
    base, token = url.split("#token=")
    assert base == "https://dash.example.com/tg/login"
    body = token.split(".")[0]
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    assert payload["uid"] == 42 and payload["exp"] == 1300 and payload["v"] == 1
    assert len(payload["id"]) >= 16


def test_two_links_never_share_an_id():
    one = dashboard_link.login_url("https://d", SECRET, 42)
    two = dashboard_link.login_url("https://d", SECRET, 42)
    assert one != two


@pytest.mark.parametrize("secret", ["short", "a" * 40, "change-me-please-change-me-please-0123", "x" * 64])
def test_weak_secrets_are_refused(secret):
    assert dashboard_link.secret_problem(secret) is not None


def test_a_strong_secret_passes():
    assert dashboard_link.secret_problem(SECRET) is None
