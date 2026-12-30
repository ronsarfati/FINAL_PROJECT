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


def test_faces_then_corrected_count(world, monkeypatch):
    monkeypatch.setattr(pages, "find_faces", lambda photo: [[.1, .2, .03, .04]] * 30)
    dana, noa = world.lecturer(), world.student()
    course = world.course(dana)
    session = int(dana.post(course + "/start").location.split("/")[-2])
    url = f"/lecturer/sessions/{session}"
    world.scan(noa, session)
    assert dana.get(url + "/live").json["photo"] is None
    assert dana.get(url + "/photo").status_code == 200
    assert len(dana.post(url + "/faces", data=b"x", content_type="image/jpeg").json["faces"]) == 30
    assert dana.get(url + "/live").json["photo"] is None  # nothing is kept until the count is saved
    assert dana.post(url + "/heads", json={"heads": 35, "found": 30}).status_code == 200
    assert dana.get(url + "/live").json["photo"] == {"heads": 35, "found": 30, "at": world.time}
    sheet = openpyxl.load_workbook(io.BytesIO(dana.get(course + "/attendance.xlsx").data))["Class photos"]
    assert [cell.value for cell in sheet[2]][1:5] == [1, 0, 35, 30]


def test_errors_are_explained(world):
    dana = world.lecturer()
    url = f"/lecturer/sessions/{world.start(dana)}"
    answer = dana.post(url + "/faces", data=b"junk", content_type="image/jpeg")
    assert answer.status_code == 400 and "could not be read" in answer.json["error"]
    assert dana.post(url + "/faces", data=b"x" * (pages.MAX_PHOTO + 1), content_type="image/jpeg").status_code == 413
    for body in ({}, [], {"heads": 3}, {"heads": -1, "found": 0}, {"heads": True, "found": 0}, {"heads": "3", "found": 0}, {"heads": 10**9, "found": 0}):
        assert dana.post(url + "/heads", json=body).status_code == 400


def test_only_the_lecturer_of_the_course(world):
    url = f"/lecturer/sessions/{world.start(world.lecturer())}"
    eve = world.lecturer("eve@example.com")
    assert eve.get(url + "/photo").status_code == 404
    assert eve.post(url + "/faces", data=jpeg(), content_type="image/jpeg").status_code == 404
    assert eve.post(url + "/heads", json={"heads": 1, "found": 1}).status_code == 404
    assert world.student().post(url + "/faces", data=jpeg(), content_type="image/jpeg").status_code == 401


def test_database_made_before_the_class_photo(tmp_path):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.executescript("CREATE TABLE sessions (id INTEGER PRIMARY KEY, course_id INTEGER, secret TEXT, opened_at REAL, closed_at REAL, lat REAL, lon REAL);"
                      "INSERT INTO sessions (id, secret) VALUES (7, 'kept');")
    old.close()
    create_tables(path)
    create_tables(path)  # a second start changes nothing
    assert sqlite3.connect(path).execute("SELECT id, secret, heads FROM sessions").fetchall() == [(7, "kept", None)]
