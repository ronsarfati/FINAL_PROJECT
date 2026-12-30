import io

import openpyxl
import pytest

from app.db import connect
from conftest import AT_HOME


class Class:
    def __init__(self, world):
        self.world, self.dana = world, world.lecturer()
        self.course = world.course(self.dana)
        self.session = int(self.dana.post(self.course + "/start").location.split("/")[-2])
        self.url = f"/lecturer/sessions/{self.session}/polls"
        self.noa = self.student("Noa Cohen", "noa@uni.example")

    def student(self, name, email, position=None):
        client = self.world.student(name, email)
        self.world.scan(client, self.session, *([position] if position else []))
        return client

    def ask(self, question="Ready?", *options):
        return self.dana.post(self.url, data={"question": question, "option": list(options)})

    def live(self):
        return self.dana.get(self.url + "/live").json


def poll_of(student):
    return student.get("/student/live").json["poll"]


def vote(student, choice, poll=None):
    return student.post("/student/vote", json={"poll": poll or poll_of(student)["id"], "choice": choice}).status_code


@pytest.fixture
def room(world):
    return Class(world)


def test_a_whole_poll(room):
    amit = room.student("Amit Bar", "amit@uni.example")
    assert room.noa.get("/student/live").json == {"session": room.session, "course": "OOP", "poll": None}
    assert room.ask("Which topic next?", "Tests", "", "Design").status_code == 302
    poll = poll_of(room.noa)
    assert (poll["options"], poll["counts"], poll["choice"]) == (["Tests", "Design"], None, None)  # no result while it is open
    assert vote(room.noa, 0) == vote(amit, 1) == 200
    assert vote(room.noa, 1) == 200  # changed their mind: still one answer
    assert (room.live()["poll"]["counts"], room.live()["present"]) == ([0, 2], 2)
    assert poll_of(room.noa)["choice"] == 1
    room.dana.post(room.url + "/end")
    assert room.live()["poll"] is None
    assert poll_of(amit)["counts"] == [0, 2] and not poll_of(amit)["open"]
    assert vote(amit, 0) == 409
    db = connect(room.world.path)
    assert db.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 0  # names are erased
    db.close()
    book = openpyxl.load_workbook(io.BytesIO(room.dana.get(room.course + "/attendance.xlsx").data))
    assert [[c.value for c in row][1:] for row in book["Polls"].iter_rows(min_row=2)] == [["Which topic next?", "Tests", 0], ["Which topic next?", "Design", 2]]


def test_yes_or_no_by_default(room):
    room.ask()
    assert poll_of(room.noa)["options"] == ["Yes", "No"]


@pytest.mark.parametrize("question, options", [("  ", ["A", "B"]), ("Q", ["only one"]), ("Q", ["Same", "same "])])
def test_wrong_question_keeps_what_was_typed(room, question, options):
    page = room.ask(question, *options)
    assert page.status_code == 400 and room.live()["poll"] is None
    assert options[0].encode() in page.data


def test_one_open_poll_at_a_time(room):
    room.ask("First?")
    room.ask("Second?")
    assert room.live()["poll"]["question"] == "First?"


def test_only_students_in_class_answer(room):
    far = room.student("Far Away", "far@uni.example", AT_HOME)
    never = room.world.student("Never Scanned", "never@uni.example")
    room.ask()
    number = poll_of(room.noa)["id"]
    for client in (far, never):
        assert client.get("/student/live").json is None
        assert vote(client, 0, number) == 409
    assert room.world.browser().post("/student/vote", json={"poll": number, "choice": 0}).status_code == 401


def test_forged_answers(room):
    room.ask()
    number = poll_of(room.noa)["id"]
    assert vote(room.noa, 2) == 409 and vote(room.noa, 0, 999) == 409
    for body in ([], {}, {"poll": number, "choice": "0"}, {"poll": number, "choice": True}, {"poll": number, "choice": -1}, {"poll": 2**70, "choice": 0}):
        assert room.noa.post("/student/vote", json=body).status_code == 400


def test_ending_the_session_ends_the_poll(room):
    room.ask()
    vote(room.noa, 0)
    room.dana.post(f"/lecturer/sessions/{room.session}/close")
    assert room.noa.get("/student/live").json is None
    page = room.dana.get(room.url).data
    assert b"1 answered" in page and b"Ask the class" not in page
    room.ask("Too late?")
    assert b"Too late?" not in room.dana.get(room.url).data


def test_delete_and_other_lecturers(room):
    room.ask("Typing mistake?")
    number = poll_of(room.noa)["id"]
    eve = room.world.lecturer("eve@example.com")
    assert eve.get(room.url).status_code == eve.get(room.url + "/live").status_code == eve.post(room.url + "/end").status_code == 404
    assert eve.post(room.url, data={"question": "Mine?"}).status_code == 404
    room.dana.post(room.url + "/end")
    assert eve.post(f"{room.url}/{number}/delete").status_code == 404
    room.dana.post(f"{room.url}/{number}/delete")
    assert b"Typing mistake?" not in room.dana.get(room.url).data and poll_of(room.noa) is None


def test_text_is_never_read_as_html(room):
    room.ask("<script>alert(1)</script>", "<b>x</b>", "y")
    page = room.dana.get(room.url).data
    assert b"<script>alert" not in page and b"<b>x</b>" not in page
