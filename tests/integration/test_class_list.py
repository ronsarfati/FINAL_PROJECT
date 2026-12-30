import io

import pytest

LIST = "Noa Cohen,noa@uni.example\nAmit Bar,amit@uni.example"


def with_list(world):
    """A lecturer, a course with a list, an open session."""
    dana = world.lecturer()
    course = world.course(dana)
    assert "2 students on the list" in dana.post(course + "/students", data={"text": LIST}).text
    return dana, course, int(dana.post(course + "/start").location.split("/")[-2])


def test_absent_students_show_up_before_they_have_an_account(world):
    dana, _, session = with_list(world)
    world.scan(world.student("noa c."), session)
    roll = world.roll(dana, session)
    assert roll["Noa Cohen"]["status"] == "present"  # the lecturer's spelling wins
    assert roll["Amit Bar"]["status"] is None
    dana.post(f"/lecturer/sessions/{session}/students", json={"email": "amit@uni.example", "present": True})  # no phone today
    assert world.roll(dana, session)["Amit Bar"]["status"] == "present"


def test_someone_not_on_the_list_waits_for_the_lecturer(world):
    dana, _, session = with_list(world)
    guest = world.student("Guest", "guest@uni.example")
    assert world.scan(guest, session) == ("review", "not_listed")
    dana.post(f"/lecturer/sessions/{session}/students", json={"email": "guest@uni.example", "present": True})
    dana.post(f"/lecturer/sessions/{session}/close")
    second = int(dana.post("/lecturer/courses/1/start").location.split("/")[-2])
    assert world.scan(guest, second) == ("present", "ok")  # accepted once, accepted for the course


def test_upload_and_bad_files(world):
    dana = world.lecturer()
    page = world.course(dana) + "/students"
    assert "1 student on the list" in dana.post(page, data={"file": (io.BytesIO(b"Noa,noa@uni.example"), "list.csv")}).text
    assert dana.post(page, data={"file": (io.BytesIO(b"PK broken"), "list.xlsx")}).status_code == 400
    assert dana.post(page, data={"text": "nothing"}).status_code == 400
    assert dana.post(page, data={"file": (io.BytesIO(b"x" * 3_000_000), "list.csv")}).status_code == 413


def test_freeing_an_account_keeps_attendance_and_locks_out_the_wrong_person(world):
    dana, course, session = with_list(world)
    impostor = world.student("Noa Cohen")
    world.scan(impostor, session)
    dana.post(course + "/students/free", data={"email": "noa@uni.example"})
    assert world.roll(dana, session)["Noa Cohen"]["status"] == "present"
    real = world.student("Noa Cohen")
    assert real.get("/student/").status_code == 200
    assert impostor.get("/student/").location == "/student/login"  # the old phone does not open the new account


def test_removed_student(world):
    dana, course, session = with_list(world)
    dana.post(course + "/students/remove", data={"email": "amit@uni.example"})
    assert "Amit Bar" not in world.roll(dana, session)


@pytest.mark.parametrize("path", ["", "/remove", "/free"])
def test_only_for_the_lecturer_of_the_course(world, path):
    dana, course, _ = with_list(world)
    world.student()
    eve = world.lecturer("eve@example.com")
    assert eve.post(course + "/students" + path, data={"text": LIST, "email": "noa@uni.example"}).status_code == 404
    assert dana.post(course + "/students/free", data={"email": "someone@uni.example"}).status_code == 404
