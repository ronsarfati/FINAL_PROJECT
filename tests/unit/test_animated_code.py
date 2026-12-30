import pytest

from app.services.animated_code import AnimatedCode
NOW = 1_800_000_000_250.0
rule = AnimatedCode("secret")
SLOT = rule.slot_at(NOW)

def codes(*back):
    return [rule.code(SLOT - n) for n in back]

@pytest.mark.parametrize("sent, reason", [
    (codes(2, 1, 0), "ok"),
    (codes(4, 2, 0), "ok"),                       # the camera missed some codes
    (codes(0), "not_enough"),                     # one photo
    (codes(0, 0, 0), "not_enough"),               # one photo sent three times
    ([], "not_enough"),
    (codes(0, 1, 2), "wrong_order"),
    (codes(9, 1, 0), "too_spread"),
    (codes(8, 7, 6), "too_old"),                  # a video forwarded 3 s later
    (codes(-1, -2, -3), "future"),
    ([*codes(2, 1), f"{SLOT}.AAAAAAAA"], "forged"),
    (["hello", "", "1"], "malformed"),
    (["²." + "A" * 8] * 3, "malformed"),
])
def test_rule(sent, reason):
    verdict = rule.verify(sent, NOW)
    assert (verdict.reason, verdict.accepted) == (reason, reason == "ok")

def test_age_limit_is_exact():
    sent, created = codes(2, 1, 0), SLOT * rule.period_ms
    assert rule.verify(sent, created + 2500).accepted
    assert not rule.verify(sent, created + 2501).accepted

def test_other_secret_or_speed_is_refused():
    assert AnimatedCode("other").verify(codes(2, 1, 0), NOW).reason == "forged"
    assert AnimatedCode("secret", 300).verify(codes(2, 1, 0), NOW).reason == "forged"
