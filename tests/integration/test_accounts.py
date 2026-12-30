import sqlite3

import pytest


def test_first_scan_leads_to_sign_up_then_to_the_scanner(world):
    phone = world.browser()
    assert phone.get("/s/1?k=1.x").location == "/student/signup"
    answer = phone.post("/student/signup", data={"name": "Noa Cohen", "login": "noa@uni.example", "password": "password1"})
    assert answer.location.startswith("/student/scan")
    assert phone.get("/s/1?k=1.x").location.startswith("/student/scan")  # already logged in


def test_log_in_and_out(world):
    dana = world.lecturer()
    dana.post("/lecturer/logout")
    assert dana.get("/lecturer/").location == "/lecturer/login"
    assert dana.post("/lecturer/login", data={"login": " DANA@example.com ", "password": "password1"}).location == "/lecturer/"
    assert dana.get("/lecturer/").status_code == 200


def test_guessing_a_password_is_blocked(world):
    world.student()
    thief = world.browser()

    def attempt(password):
        return thief.post("/student/login", data={"login": "noa@uni.example", "password": password})

    for _ in range(5):
        assert "Wrong login or password" in attempt("wrong-one").text
    assert "Too many attempts" in attempt("password1").text
    world.time += 301
    assert attempt("password1").status_code == 302


@pytest.mark.parametrize("role, change", [
    ("student", {"name": " "}), ("student", {"login": "300000001"}), ("student", {"login": "noa@gmail.com"}),
    ("student", {"login": "noa@uni.example.evil.com"}), ("student", {"login": "noa@evil.uni.example"}), ("student", {"password": "short"}),
    ("lecturer", {"login": "not an e-mail"}), ("lecturer", {"password": ""}),
])
def test_bad_sign_up(world, role, change):
    good = {"name": "Noa Cohen", "login": "noa@uni.example" if role == "student" else "a@b.co", "password": "password1"}
    assert world.browser().post(f"/{role}/signup", data={**good, **change}).status_code == 400


def test_student_email_is_unique(world):
    world.student()
    answer = world.browser().post("/student/signup", data={"name": "Other", "login": " NOA@uni.example", "password": "password1"})
    assert "already exists" in answer.text


def test_other_lecturers_and_students_see_nothing(world):
    dana = world.lecturer()
    session = world.start(dana)
    pages = ["/lecturer/courses/1", *(f"/lecturer/sessions/{session}{end}" for end in ("", "/live", "/frames", "/projector"))]
    eve, noa = world.lecturer("eve@example.com"), world.student()
    for page in pages:
        assert dana.get(page).status_code == 200
        assert eve.get(page).status_code == 404
        assert noa.get(page).status_code in (302, 401)
    for page in ("/lecturer/courses/1/start", f"/lecturer/sessions/{session}/close"):
        assert eve.post(page).status_code == 404
    assert eve.post(f"/lecturer/sessions/{session}/students", json={"email": "noa@uni.example", "present": True}).status_code == 404


def test_requests_sent_by_another_site_are_refused(world):
    assert world.lecturer().post("/lecturer/courses", data={"name": "x"}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_names_are_escaped(world):
    dana = world.lecturer()
    dana.post("/lecturer/courses", data={"name": "<script>alert(1)</script>"})
    assert "<script>alert" not in dana.get("/lecturer/").text


@pytest.mark.parametrize("data", [{}, {"lat": "x", "lon": "1"}, {"lat": "95", "lon": "1"}, {"lat": "nan", "lon": "1"}])
def test_bad_room_position(world, data):
    dana = world.lecturer()
    assert dana.post(world.course(dana) + "/location", data=data).status_code == 400


def test_password_is_not_stored(world):
    world.student()
    dump = "\n".join(sqlite3.connect(world.path).iterdump())
    assert "noa@uni.example" in dump and "password1" not in dump


def test_lecturer_code_when_the_site_is_online(world):
    form = {"name": "Dana Levi", "login": "dana@example.com", "password": "password1"}
    world.app.config["LECTURER_CODE"] = "open sesame"
    assert "Wrong lecturer code" in world.browser().post("/lecturer/signup", data=form).text
    assert "Wrong lecturer code" in world.browser().post("/lecturer/signup", data={**form, "code": "x"}).text
    assert world.browser().post("/lecturer/signup", data={**form, "code": "open sesame"}).status_code == 302
    assert world.student()  # students need no code
