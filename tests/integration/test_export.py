import io

import openpyxl

from conftest import AT_HOME


def book(client, course):
    answer = client.get(course + "/attendance.xlsx")
    assert answer.status_code == 200
    return openpyxl.load_workbook(io.BytesIO(answer.data))


def test_excel_file(world):
    dana, noa = world.lecturer(), world.student("Noa Cohen", "noa@uni.example")
    amit, trap = world.student("Amit Bar", "amit@uni.example"), world.student("=1+1", "trap@uni.example")
    course = world.course(dana)
    first = int(dana.post(course + "/start").location.split("/")[-2])
    world.scan(noa, first)
    world.scan(trap, first)
    dana.post(f"/lecturer/sessions/{first}/close")
    world.time += 7 * 86400
    second = int(dana.post(course + "/start").location.split("/")[-2])
    world.scan(noa, second)
    world.scan(amit, second, AT_HOME)
    world.scan(trap, second, None)

    file = book(dana, course)
    rows = [[cell.value for cell in row] for row in file["Attendance"].iter_rows(min_row=2)]
    assert rows == [["=1+1", "trap@uni.example", "Present", "To check", 1, 2, .5],
                    ["Amit Bar", "amit@uni.example", "Absent", "Refused", 0, 2, 0],
                    ["Noa Cohen", "noa@uni.example", "Present", "Present", 2, 2, 1]]
    assert file["Attendance"]["A2"].data_type == "s"  # a text, not a formula
    header = [cell.value for cell in file["Attendance"][1]]
    assert header[2] < header[3]  # oldest session first
    details = [[cell.value for cell in row] for row in file["Details"].iter_rows(min_row=2)]
    assert ["Amit Bar", "amit@uni.example", "Refused", "Outside the zone"] in [row[1:5] for row in details]


def test_excel_without_any_session_and_with_an_odd_name(world):
    dana = world.lecturer()
    course = dana.post("/lecturer/courses", data={"name": 'מבוא / "OOP"'}).location
    assert book(dana, course)["Attendance"]["A1"].value == "Student"


def test_other_lecturer_cannot_download(world):
    course = world.course(world.lecturer())
    assert world.lecturer("eve@example.com").get(course + "/attendance.xlsx").status_code == 404


def test_location_refused_on_the_phone_is_shown_as_such(world):
    dana, noa = world.lecturer(), world.student()
    session = world.start(dana)
    answer = noa.post("/api/check-in", json={"session": session, "codes": world.codes(session), "position": None, "denied": True})
    assert answer.json == {"status": "review", "reason": "denied"}
