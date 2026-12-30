import cv2
import numpy as np
import pytest

from animated_code import AnimatedCode
from server import create_app, qr_rows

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


@pytest.fixture
def client():
    return create_app("https://long-example-name-for-tests.trycloudflare.com", "secret", lambda: NOW).test_client()


def test_qr_images_decode_and_check_in(client):
    read = []
    for frame in client.get("/projector/frames").json["frames"][:3]:
        image = np.pad(np.array([[255 * (c == "0") for c in row] for row in frame["rows"]], np.uint8), 4, constant_values=255)
        text, *_ = cv2.QRCodeDetector().detectAndDecode(cv2.resize(image, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST))
        read.append(text.split("k=")[1])
    assert read == codes(0, -1, -2)


def test_scan_is_recorded(client):
    answer = client.post("/api/scan", json={"codes": codes(2, 1, 0), "seat": "back", "total_ms": 1800})
    assert answer.json == {"accepted": True, "reason": "ok"}
    row = client.get("/projector/results").json[0]
    assert (row["seat"], row["total_ms"], row["accepted"]) == ("back", 1800, True)


@pytest.mark.parametrize("path", ["/projector", "/projector/frames", "/projector/results"])
def test_phones_never_get_future_codes(client, path):
    assert client.get(path).status_code == 200
    assert client.get(path, headers={"Host": "x.trycloudflare.com"}).status_code == 404


@pytest.mark.parametrize("body", [None, [], {}, {"codes": "abc"}, {"codes": [1, 2, 3]}, {"codes": ["a"] * 11}])
def test_bad_requests(client, body):
    assert client.post("/api/scan", json=body).status_code == 400


def test_qr_size_is_constant():
    assert len({len(qr_rows(f"https://a-b-c.trycloudflare.com/s?k={rule.code(SLOT + n)}")) for n in range(50)}) == 1


def test_phone_on_the_wifi_cannot_fake_a_local_projector():
    client = create_app("https://192.168.1.2:5071").test_client()
    faked = {"base_url": "http://localhost:5070", "environ_overrides": {"REMOTE_ADDR": "192.168.1.7"}}
    assert client.get("/projector/frames", **faked).status_code == 404
    assert client.get("/s", **faked).status_code == 200
