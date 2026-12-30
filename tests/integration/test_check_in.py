import sqlite3

import cv2
import numpy as np
import pytest

from conftest import AT_HOME, IN_CLASS


def test_student_in_class_is_present(world):
    dana, noa = world.lecturer(), world.student()
    session = world.start(dana)
    assert world.scan(noa, session) == ("present", "ok")
    assert world.roll(dana, session)["Noa Cohen"]["status"] == "present"
    assert "Present" in noa.get("/student/attendance").text


def test_student_at_home_is_refused_and_the_lecturer_is_told(world):
    dana, noa = world.lecturer(), world.student()
    session = world.start(dana)
    assert world.scan(noa, session, AT_HOME) == ("refused", "far")
    row = world.roll(dana, session)["Noa Cohen"]
    assert (row["status"], row["outside_m"]) == ("refused", 40_000)


def test_coming_to_class_later_is_accepted_but_the_alert_stays(world):
    dana, noa = world.lecturer(), world.student()
    session = world.start(dana)
    world.scan(noa, session, AT_HOME)
    world.time += 3600
    assert world.scan(noa, session) == ("present", "ok")
    row = world.roll(dana, session)["Noa Cohen"]
    assert (row["status"], row["outside_m"]) == ("present", 40_000)
    assert world.scan(noa, session, AT_HOME) == ("present", "ok")  # a later scan does not undo it


@pytest.mark.parametrize("position", [None, {}, "here", {**IN_CLASS, "accuracy": 3000}])
def test_unknown_position_goes_to_the_lecturer(world, position):
    dana, noa = world.lecturer(), world.student()
    assert world.scan(noa, world.start(dana), position)[0] == "review"


def test_location_can_be_off(world):
    dana, noa = world.lecturer(), world.student()
    assert world.scan(noa, world.start(dana, check=False), AT_HOME) == ("present", "ok")


def test_one_phone_cannot_check_in_two_students(world):
    dana, phone = world.lecturer(), world.student()
    session = world.start(dana)
    world.scan(phone, session)
    phone.post("/student/logout")
    world.student("Absent Friend", "absent@uni.example", client=phone)
    assert world.scan(phone, session) == ("review", "same_phone")


def test_photo_late_video_and_other_session_are_refused(world):
    dana, noa = world.lecturer(), world.student()
    session, other = world.start(dana), world.start(dana)
    assert world.scan(noa, session, codes=world.codes(session, (0, 0, 0))) == ("retry", "not_enough")
    assert world.scan(noa, session, codes=world.codes(other)) == ("retry", "forged")
    old = world.codes(session)
    world.time += 3
    assert world.scan(noa, session, codes=old) == ("retry", "too_old")
    assert world.roll(dana, session) == {}


def test_closed_session(world):
    dana, noa = world.lecturer(), world.student()
    session = world.start(dana)
    dana.post(f"/lecturer/sessions/{session}/close")
    assert world.scan(noa, session) == ("retry", "closed")
    assert dana.get(f"/lecturer/sessions/{session}/frames").json == {"closed": True}
    assert dana.get(f"/lecturer/sessions/{session}/projector").status_code == 302


def test_lecturer_has_the_last_word(world):
    dana, noa = world.lecturer(), world.student()
    session = world.start(dana)
    world.scan(noa, session, AT_HOME)
    url, email = f"/lecturer/sessions/{session}/students", "noa@uni.example"
    assert dana.post(url, json={"email": email, "present": True}).json == {"ok": True}
    assert world.roll(dana, session)["Noa Cohen"]["status"] == "present"
    dana.post(url, json={"email": email, "present": False})
    assert world.scan(noa, session) == ("refused", "lecturer")
    assert dana.post(url, json={"email": email, "present": "yes"}).status_code == 400
    assert dana.post(url, json={"email": "x@uni.example", "present": True}).status_code == 404


def test_absent_students_of_the_course_are_listed(world):
    dana, noa = world.lecturer(), world.student()
    course = world.course(dana)
    first = int(dana.post(course + "/start").location.split("/")[-2])
    world.scan(noa, first)
    dana.post(f"/lecturer/sessions/{first}/close")
    second = int(dana.post(course + "/start").location.split("/")[-2])
    assert second != first
    assert int(dana.post(course + "/start").location.split("/")[-2]) == second  # double click
    assert world.roll(dana, second)["Noa Cohen"]["status"] is None


def test_student_position_is_never_stored(world):
    dana, noa = world.lecturer(), world.student()
    world.scan(noa, world.start(dana), {"lat": 32.111222, "lon": 34.333444, "accuracy": 7})
    dump = "\n".join(sqlite3.connect(world.path).iterdump())
    assert "noa@uni.example" in dump
    assert "32.111" not in dump and "34.333" not in dump


def test_projected_codes_decode_and_check_in(world):
    dana, noa = world.lecturer(), world.student()
    session = world.start(dana)
    data = dana.get(f"/lecturer/sessions/{session}/frames").json
    codes = []
    for frame in data["frames"][:3]:
        image = np.pad(np.array([[255 * (c == "0") for c in row] for row in frame["rows"]], np.uint8), 4, constant_values=255)
        # OpenCV misses a valid code at one size now and then, so try a few.
        read = (cv2.QRCodeDetector().detectAndDecode(cv2.resize(image, None, fx=size, fy=size, interpolation=cv2.INTER_NEAREST))[0]
                for size in (8, 6, 10, 5, 12))
        text = next(filter(None, read), "")
        address, code = text.split("?k=")
        assert address.endswith(f"/s/{session}")
        codes.append(code)
    world.time += 1
    assert world.scan(noa, session, codes=codes) == ("present", "ok")
    assert dana.get(f"/lecturer/sessions/{session}/frames").json["present"] == 1


@pytest.mark.parametrize("body", [[], {}, {"session": 1}, {"session": "1", "codes": []}, {"session": True, "codes": []},
                                  {"session": 10**30, "codes": []}, {"session": 1, "codes": [1, 2, 3]}, {"session": 1, "codes": ["a"] * 11}])
def test_bad_requests(world, body):
    assert world.student().post("/api/check-in", json=body).status_code == 400
