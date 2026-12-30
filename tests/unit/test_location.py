import pytest

from app.services.location import Position, distance_m, judge, rounded

ROOM = Position(32.10365, 35.20745)
METRE = 1 / 111_195  # degrees of latitude


def phone(metres, accuracy):
    return Position(ROOM.lat + metres * METRE, ROOM.lon, accuracy)


@pytest.mark.parametrize("metres, accuracy, expected", [
    (0, 10, ("present", "ok")),
    (199, 10, ("present", "ok")),
    (199, 200, ("present", "ok")),
    (201, 10, ("review", "vague")),       # could be inside
    (250, 60, ("review", "vague")),
    (250, 40, ("refused", "far")),        # outside, even with the margin of error
    (0, 5000, ("review", "vague")),       # iPhone with "precise location" off
    (40_000, 5000, ("refused", "far")),
    (40_000, 50_000, ("review", "vague")),
])
def test_zone(metres, accuracy, expected):
    assert judge(ROOM, phone(metres, accuracy))[:2] == expected


def test_no_position_is_checked_by_the_lecturer_and_no_room_means_no_check():
    assert judge(ROOM, None)[0] == "review"
    assert judge(None, None)[0] == judge(None, phone(40_000, 1))[0] == "present"


def test_distance_and_rounding():
    assert distance_m(ROOM, Position(32.0853, 34.7818)) == pytest.approx(40_100, rel=.01)
    assert distance_m(Position(0, 179.999), Position(0, -179.999)) == pytest.approx(222, rel=.01)
    assert [rounded(d) for d in (0, 24, 26, 260, 1499, 40_100)] == [0, 0, 50, 250, 1000, 40_000]


@pytest.mark.parametrize("raw", [
    None, [], "x", {}, {"lat": 1, "lon": 2}, {"lat": "32", "lon": 35, "accuracy": 1}, {"lat": True, "lon": 35, "accuracy": 1},
    {"lat": 91, "lon": 0, "accuracy": 1}, {"lat": 0, "lon": 181, "accuracy": 1}, {"lat": 0, "lon": 0, "accuracy": -1},
    {"lat": float("nan"), "lon": 0, "accuracy": 1}, {"lat": 0, "lon": 0, "accuracy": float("inf")},
])
def test_impossible_positions(raw):
    assert Position.parse(raw) is None
