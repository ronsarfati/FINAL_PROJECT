import io
import threading
import time
from pathlib import Path

import pytest
from pypdf import PdfWriter

from app.errors import UserError
from app.repositories.summaries import A_DAY, LONGEST_S
from app.services.summaries import render

TEXT = "# Design patterns\n\n## Context\n\nWhy **patterns** matter (p. 1)."


class FakeWriter:
    """Stands for the AI: answers at once, or waits for `go`."""

    def __init__(self):
        self.asked, self.answer, self.go = [], TEXT, threading.Event()
        self.go.set()

    def write(self, sources, covered, language):
        self.asked.append((sources, covered, language))
        self.go.wait(5)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def pdf(pages=2, password=None):
    writer, file = PdfWriter(), io.BytesIO()
    for _ in range(pages):
        writer.add_blank_page(200, 200)
    if password:
        writer.encrypt(password)
    writer.write(file)
    return file.getvalue()


class Room:
    def __init__(self, world):
        self.world, self.writer = world, FakeWriter()
        world.app.config["SUMMARY_WRITER"] = self.writer
        self.dana, self.noa = world.lecturer(), world.student()
        self.session = world.start(self.dana)
        self.url = f"/lecturer/sessions/{self.session}/summary"
        self.read = f"/student/summaries/{self.session}"

    def send(self, *files, client=None, wait=True, **fields):
        answer = (client or self.dana).post(self.url + "/write", data={"pdf": [(io.BytesIO(data), name) for name, data in files], **fields},
                                            content_type="multipart/form-data")
        for _ in range(500):
            if not wait or not self.dana.get(self.url + "/live").json["writing"]:
                break
            time.sleep(.01)
        return answer

    def page(self):
        return self.dana.get(self.url).text


@pytest.fixture
def room(world):
    return Room(world)


def test_from_pdf_to_students(world, room):
    world.scan(room.noa, room.session)
    assert room.send(("slides.pdf", pdf()), notes="שיעור", covered=" slides  1-25 ", language="he").status_code == 302
    sources, covered, language = room.writer.asked[0]
    assert [s.name for s in sources] == ["slides.pdf", "Lecturer's notes"] and sources[0].content.startswith(b"%PDF") and sources[1].content == "שיעור"
    assert (covered, language) == ("slides 1-25", "he")
    assert "<strong>patterns</strong>" in room.page() and "Draft: only you" in room.page()
    assert room.noa.get(room.read).status_code == 404 and "Design patterns" not in room.noa.get("/student/summaries").text

    room.dana.post(room.url, data={"text": TEXT + "\n\nCorrected."})
    room.dana.post(room.url + "/publish")
    assert "Design patterns" in room.noa.get("/student/summaries").text and "Corrected." in room.noa.get(room.read).text
    assert "Published" in room.dana.get("/lecturer/summaries").text
    room.dana.post(room.url + "/hide")
    assert room.noa.get(room.read).status_code == 404


def test_only_the_course_can_read_it(world, room):
    world.scan(room.noa, room.session)
    room.dana.post(room.url, data={"text": TEXT})
    room.dana.post(room.url + "/publish")
    stranger, other = world.student("Avi", "avi@uni.example"), world.lecturer("other@example.com")
    assert stranger.get(room.read).status_code == 404 and "Design" not in stranger.get("/student/summaries").text
    assert world.browser().get(room.read).status_code == 302
    for address in ("", "/live"):
        assert other.get(room.url + address).status_code == 404
    for address in ("", "/write", "/publish", "/hide", "/delete"):
        assert other.post(room.url + address, data={"text": "x", "notes": "x"}).status_code == 404
    assert not room.writer.asked and "Design" not in other.get("/lecturer/summaries").text


def test_student_of_the_course_who_missed_the_class_can_read_it(world, room):
    course = room.dana.get("/lecturer/").text.split('href="/lecturer/courses/')[1].split('"')[0]
    room.dana.post(f"/lecturer/courses/{course}/students", data={"text": "Noa Cohen, noa@uni.example"})
    room.dana.post(room.url, data={"text": TEXT})
    room.dana.post(room.url + "/publish")
    assert room.noa.get(room.read).status_code == 200


@pytest.mark.parametrize("files, words", [
    ([], "Choose a PDF"), ([("a.pptx", b"PK...")], "is not a PDF"), ([("a.pdf", b"%PDF-1.7 broken")], "could not be read"),
    ([("a.pdf", pdf(60)), ("b.pdf", pdf(41))], "101 pages"), ([("a.pdf", pdf(password="x"))], "protected")])
def test_refused_files_cost_nothing(room, files, words):
    answer = room.send(*files, covered="Slides <1>")
    assert answer.status_code == 400 and words in answer.text and "Slides &lt;1&gt;" in answer.text
    assert not room.writer.asked


def test_too_big(room):
    assert room.send(("a.pdf", b"%PDF-" + bytes(22 * 1024 * 1024))).status_code == 413


def test_nothing_changes_while_the_ai_writes(room):
    room.writer.go.clear()
    room.send(notes="one", wait=False)
    assert "is writing" in room.page()
    room.send(notes="two", wait=False)  # double click
    assert room.dana.post(room.url, data={"text": "mine"}).status_code == 400
    room.dana.post(room.url + "/publish")
    room.dana.post(room.url + "/delete")
    assert room.dana.get(room.url + "/live").json == {"writing": True}
    room.writer.go.set()
    for _ in range(500):
        if "Draft: only you" in room.page():
            break
        time.sleep(.01)
    assert "Draft: only you" in room.page() and len(room.writer.asked) == 1


def test_a_published_summary_is_not_replaced(room):
    room.send(notes="one")
    room.dana.post(room.url + "/publish")
    room.send(notes="two")
    assert len(room.writer.asked) == 1 and "Published" in room.page()


@pytest.mark.parametrize("problem, words", [(UserError("No credit left."), "No credit left."), (RuntimeError("secret"), "could not be written")])
def test_failure_keeps_the_previous_draft(room, problem, words):
    room.dana.post(room.url, data={"text": TEXT})
    room.writer.answer = problem
    room.send(notes="again")
    page = room.page()
    assert words in page and "secret" not in page and "<strong>patterns</strong>" in page


def test_interrupted_work_does_not_block_and_cannot_come_back(world, room):
    room.writer.go.clear()
    room.send(notes="one", wait=False)
    world.time += LONGEST_S + 1
    assert "was interrupted" in room.page()
    room.dana.post(room.url, data={"text": "# Mine"})
    room.writer.go.set()
    time.sleep(.2)
    assert "Design patterns" not in room.page()


def test_daily_limit(world, room):
    for _ in range(A_DAY):
        assert room.send(notes="x").status_code == 302
    answer = room.send(notes="x")
    assert answer.status_code == 400 and "limit" in answer.text and len(room.writer.asked) == A_DAY
    world.time += 86401
    assert room.send(notes="x").status_code == 302


def test_dangerous_text_is_only_shown(room):
    room.dana.post(room.url, data={"text": "# T\n\n<script>alert(1)</script> [x](javascript:alert(1)) ![i](https://evil.example/a.png)"})
    article = room.page().split("<article")[1].split("</article>")[0]
    assert "<script" not in article and "<img" not in article and "<a " not in article


def test_without_a_key_the_lecturer_writes_it(world, room):
    world.app.config["SUMMARY_WRITER"] = None
    assert "Write it from your documents" not in room.page() and "Write it myself" in room.page()
    assert room.dana.post(room.url + "/write", data={"notes": "x"}).status_code == 404
    assert room.dana.post(room.url, data={"text": " "}).status_code == 400


def test_delete(room):
    room.dana.post(room.url, data={"text": TEXT})
    room.dana.post(room.url + "/delete")
    assert "Design patterns" not in room.page()


def test_formulas_and_tables_keep_their_direction_in_hebrew():
    html = render("שיעור `2^n`\n\n| x | y |\n|---|---|\n| 0 | 1 |\n\n<table>")
    assert '<table dir="auto">' in html and "&lt;table&gt;" in html
    css = (Path(__file__).parents[2] / "app/static/css/app.css").read_text()
    assert ".summary code{font-size:.92em;direction:ltr;unicode-bidi:isolate}" in css
