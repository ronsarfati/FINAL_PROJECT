import pytest

from app import create_app
from app.db import connect
from app.services.attendance import PERIOD_MS
from app.services.animated_code import AnimatedCode

ROOM = {"lat": 32.10365, "lon": 35.20745}
IN_CLASS = {**ROOM, "accuracy": 20}
AT_HOME = {"lat": 32.0853, "lon": 34.7818, "accuracy": 20}  # Tel Aviv, about 40 km away


class World:
    """A running app, a clock that moves by hand, and shortcuts for what people do."""

    def __init__(self, path):
        self.time = 1_800_000_000.25
        self.path = str(path)
        self.app = create_app(self.path, "test key", lambda: self.time, "uni.example")

    def browser(self):
        return self.app.test_client()

    def lecturer(self, login="dana@example.com"):
        client = self.browser()
        client.post("/lecturer/signup", data={"name": "Dana Levi", "login": login, "password": "password1"})
        return client

    def student(self, name="Noa Cohen", email="noa@uni.example", client=None):
        client = client or self.browser()
        assert client.post("/student/signup", data={"name": name, "login": email, "password": "password1"}).status_code == 302
        return client

    def course(self, lecturer, check=True):
        """Create a course; returns its address."""
        url = lecturer.post("/lecturer/courses", data={"name": "OOP"}).location
        lecturer.post(url + "/location", data={**ROOM, **({"check": "on"} if check else {})})
        return url

    def start(self, lecturer, check=True):
        """Create a course and open a session; returns its number."""
        return int(lecturer.post(self.course(lecturer, check) + "/start").location.split("/")[-2])

    def codes(self, session, back=(2, 1, 0)):
        db = connect(self.path)
        code = AnimatedCode(db.execute("SELECT secret FROM sessions WHERE id = ?", (session,)).fetchone()[0], PERIOD_MS)
        db.close()
        return [code.code(code.slot_at(self.time * 1000) - n) for n in back]

    def scan(self, client, session, position=IN_CLASS, codes=None):
        answer = client.post("/api/check-in", json={"session": session, "position": position, "codes": codes or self.codes(session)})
        assert answer.status_code == 200, answer.text
        return answer.json["status"], answer.json["reason"]

    def roll(self, lecturer, session):
        return {s["name"]: s for s in lecturer.get(f"/lecturer/sessions/{session}/live").json["students"]}


@pytest.fixture
def world(tmp_path):
    return World(tmp_path / "test.db")
