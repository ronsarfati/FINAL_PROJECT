import io
import sqlite3

import cv2
import numpy as np
import openpyxl
import pytest

from app.adapters.face_finder import find_faces
from app.db import create_tables
from app.errors import UserError
from app.web import lecturer as pages


def jpeg(width=400, height=300):
    return cv2.imencode(".jpg", np.full((height, width, 3), 200, np.uint8))[1].tobytes()


def test_picture_without_anybody():
    assert find_faces(jpeg()) == []


@pytest.mark.parametrize("data", [b"", b"not a picture", jpeg()[:50]])
def test_unreadable_picture(data):
    with pytest.raises(UserError):
        find_faces(data)


def test_huge_picture_is_refused():
    with pytest.raises(UserError):
        find_faces(cv2.imencode(".png", np.zeros((5000, 5000), np.uint8))[1].tobytes())


FOUND = [[.1, .2, .03, .04]] * 30
ADDED = [.5, .5, .03, .04, 1]


@pytest.fixture
def day(world, monkeypatch):
    """A session with one student who scanned, and a class photo where 30 faces are found."""
    monkeypatch.setattr(pages, "find_faces", lambda photo: FOUND)
    dana = world.lecturer()
    course = world.course(dana)
    session = int(dana.post(course + "/start").location.split("/")[-2])
    world.scan(world.student(), session)
    url = f"/lecturer/sessions/{session}"
    answer = dana.post(url + "/faces", data=b"the photo", content_type="image/jpeg").json
    return dana, course, url, answer


def test_photo_is_kept_with_the_session(world, day):
    dana, course, url, answer = day
    assert (len(answer["frames"]), answer["found"], answer["at"]) == (30, 30, world.time)
    assert dana.get(url + "/live").json["photo"] == {"heads": 30, "found": 30, "at": world.time, "kept": True}
    picture = dana.get(url + "/photo.jpg")
    assert (picture.data, picture.mimetype, picture.headers["Cache-Control"]) == (b"the photo", "image/jpeg", "no-store")
    assert dana.get(url + "/faces").json == answer
    assert b"data-kept" in dana.get(url + "/photo").data


def test_people_added_by_the_lecturer(world, day):
    dana, course, url, answer = day
    frames = answer["frames"] + [ADDED] * 5
    assert dana.post(url + "/heads", json={"frames": frames, "at": answer["at"]}).status_code == 200
    assert dana.get(url + "/faces").json["frames"] == frames
    assert b"1 present, 35 on the photo" in dana.get(course).data
    sheet = openpyxl.load_workbook(io.BytesIO(dana.get(course + "/attendance.xlsx").data))["Sessions"]
    assert [cell.value for cell in sheet[2]][1:8] == [None, 1, 1, 0, 0, 35, 30]


def test_new_photo_replaces_the_previous_one(world, day):
    dana, _, url, first = day
    world.time += 60
    dana.post(url + "/faces", data=b"second", content_type="image/jpeg")
    assert dana.get(url + "/photo.jpg").data == b"second"
    late = dana.post(url + "/heads", json={"frames": [ADDED], "at": first["at"]})  # a tab still showing the first photo
    assert late.status_code == 409 and dana.get(url + "/live").json["photo"]["heads"] == 30


def test_deleted_photo_leaves_only_the_number(world, day):
    dana, _, url, answer = day
    assert dana.post(url + "/photo/delete").status_code == 302
    assert dana.get(url + "/photo.jpg").status_code == dana.get(url + "/faces").status_code == 404
    assert dana.get(url + "/live").json["photo"] == {"heads": 30, "found": 30, "at": world.time, "kept": False}
    assert dana.post(url + "/heads", json={"frames": [], "at": answer["at"]}).status_code == 409
    assert dana.get(url + "/photo").status_code == 200


def test_errors_are_explained(world, day):
    dana, _, url, answer = day
    assert dana.post(url + "/faces", data=b"x" * (pages.MAX_PHOTO + 1), content_type="image/jpeg").status_code == 413
    good = answer["frames"]
    for body in ({}, [], {"frames": good}, {"frames": "x", "at": 1}, {"frames": [[1, 2]], "at": 1}, {"frames": [[0, 0, 0, 0, 5]], "at": 1},
                 {"frames": [["0", 0, 0, 0, 0]], "at": 1}, {"frames": [[9, 0, 0, 0, 0]], "at": 1}, {"frames": [ADDED] * 5001, "at": 1}):
        assert dana.post(url + "/heads", json=body).status_code == 400


def test_unreadable_photo_changes_nothing(world):
    dana = world.lecturer()
    url = f"/lecturer/sessions/{world.start(dana)}"
    answer = dana.post(url + "/faces", data=b"junk", content_type="image/jpeg")
    assert answer.status_code == 400 and "could not be read" in answer.json["error"]
    assert dana.get(url + "/live").json["photo"] is None


def test_nobody_else_sees_the_photo(world, day):
    _, _, url, answer = day
    eve, visitor = world.lecturer("eve@example.com"), world.browser()
    for page in ("/photo", "/photo.jpg", "/faces"):
        assert eve.get(url + page).status_code == 404
        assert visitor.get(url + page).status_code in (302, 401)
    assert eve.post(url + "/faces", data=b"x", content_type="image/jpeg").status_code == 404
    assert eve.post(url + "/heads", json={"frames": [], "at": answer["at"]}).status_code == 404
    assert eve.post(url + "/photo/delete").status_code == 404


def test_database_made_before_the_class_photo(tmp_path):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.executescript("CREATE TABLE sessions (id INTEGER PRIMARY KEY, course_id INTEGER, secret TEXT, opened_at REAL, closed_at REAL, lat REAL, lon REAL);"
                      "INSERT INTO sessions (id, secret) VALUES (7, 'kept');")
    old.close()
    create_tables(path)
    create_tables(path)  # a second start changes nothing
    assert sqlite3.connect(path).execute("SELECT id, secret, heads FROM sessions").fetchall() == [(7, "kept", None)]
