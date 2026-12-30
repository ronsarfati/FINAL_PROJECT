import io

import openpyxl
import pytest

from app.db import connect
from conftest import AT_HOME


@pytest.fixture
def room(world):
    dana, noa = world.lecturer(), world.student()
    course = world.course(dana)
    session = int(dana.post(course + "/start").location.split("/")[-2])
    world.scan(noa, session)
    return dana, noa, course, session


def say(student, session, text="Can you repeat?"):
    answer = student.post("/student/comment", json={"session": session, "text": text})
    return answer.json["result"] if answer.status_code == 200 else answer.status_code


def seen(lecturer, session):
    return lecturer.get(f"/lecturer/sessions/{session}/comments/live").json


def test_comment_reaches_the_lecturer_without_a_name(world, room):
    dana, noa, _, session = room
    assert say(noa, session, "  Can you repeat?\nשאלה 🙂 ") == "sent"
    assert seen(dana, session) == [{"id": 1, "text": "Can you repeat?\nשאלה 🙂", "at": world.time, "answered": 0}]
    assert dana.get(f"/lecturer/sessions/{session}/live").json["comments"] == 1


def test_not_too_often(world, room):
    dana, noa, _, session = room
    assert [say(noa, session), say(noa, session)] == ["sent", "wait"]
    amit = world.student("Amit Bar", "amit@uni.example")
    world.scan(amit, session)
    assert say(amit, session) == "sent"  # each student has their own limit
    for _ in range(40):
        world.time += 11
        say(noa, session)
    assert len(seen(dana, session)) == 31 and say(noa, session) == "wait"


def test_answered_then_deleted(world, room):
    dana, noa, _, session = room
    say(noa, session)
    url = f"/lecturer/sessions/{session}/comments/1/"
    dana.post(url + "answer")
    assert seen(dana, session)[0]["answered"] == 1 and dana.get(f"/lecturer/sessions/{session}/live").json["comments"] == 0
    dana.post(url + "reopen")
    assert seen(dana, session)[0]["answered"] == 0
    dana.post(url + "delete")
    assert seen(dana, session) == []


def test_end_of_the_session(world, room):
    dana, noa, course, session = room
    say(noa, session, "=1+1 \x01 bell")
    dana.post(f"/lecturer/sessions/{session}/close")
    world.time += 60
    assert say(noa, session) == "closed"
    db = connect(world.path)
    assert db.execute("SELECT email FROM comments").fetchone()[0] is None
    db.close()
    sheet = openpyxl.load_workbook(io.BytesIO(dana.get(course + "/attendance.xlsx").data))["Comments"]
    assert (sheet["C2"].value, sheet["C2"].data_type) == ("=1+1  bell", "s")


def test_only_students_in_class(world, room):
    _, _, _, session = room
    far, never = world.student("Far", "far@uni.example"), world.student("Never", "never@uni.example")
    world.scan(far, session, AT_HOME)
    assert say(far, session) == say(never, session) == "closed"
    assert say(world.browser(), session) == 401


def test_other_lecturers_and_forged_requests(world, room):
    dana, noa, _, session = room
    say(noa, session)
    eve = world.lecturer("eve@example.com")
    url = f"/lecturer/sessions/{session}/comments"
    assert eve.get(url).status_code == eve.get(url + "/live").status_code == eve.post(url + "/1/delete").status_code == 404
    mine = world.start(eve)
    eve.post(f"/lecturer/sessions/{mine}/comments/1/delete")  # the number of a comment of another session
    assert len(seen(dana, session)) == 1
    world.time += 60
    for body in ([], {}, {"session": session}, {"session": session, "text": " "}, {"session": "1", "text": "x"}, {"session": 2**70, "text": "x"}):
        assert noa.post("/student/comment", json=body).status_code == 400
    assert noa.post("/student/comment", data='{"session": %d, "text": "half \\ud83d emoji"}' % session, content_type="application/json").json["result"] == "sent"
    world.time += 60
    say(noa, session, "x" * 2000)
    assert len(seen(dana, session)[-1]["text"]) == 500
