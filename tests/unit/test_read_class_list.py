import io

import openpyxl
import pytest

from app.errors import UserError
from app.services.class_list import read_class_list


def excel(*rows):
    book, file = openpyxl.Workbook(), io.BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(file)
    return file.getvalue()


def read(data):
    return read_class_list(data if isinstance(data, bytes) else data.encode(), "uni.example")


def test_excel_with_titles_ignores_id_numbers():
    data = excel(["ת.ז", "שם משפחה", "שם פרטי", "מייל"], [123456789, "כהן", "נועה", "Noa@UNI.example"], [None] * 4, [987654321, "בר", "עמית", None])
    assert read(data) == ({"noa@uni.example": "נועה כהן"}, [4])


@pytest.mark.parametrize("text", [
    "Noa Cohen,noa@uni.example", "noa@uni.example;Noa;Cohen", "123456789\tNoa Cohen\tnoa@uni.example\tCS", "Noa Cohen <noa@uni.example>",
    "Name,Email\nNoa Cohen,noa@uni.example", "\ufeffFirst name,ID,Last name,Email\r\nNoa,123456789,Cohen,noa@uni.example\r\n",
])
def test_text_forms(text):
    found, skipped = read(text)
    assert skipped == [] and found["noa@uni.example"].startswith("Noa Cohen")
    assert "123456789" not in str(found)


def test_other_addresses_are_skipped_and_a_name_can_be_missing():
    assert read("noa@uni.example\nAmit,amit@gmail.com\nEve,eve@uni.example.evil.com") == ({"noa@uni.example": "noa"}, [2, 3])


def test_hebrew_from_windows():
    assert read("נועה כהן,noa@uni.example".encode("cp1255"))[0] == {"noa@uni.example": "נועה כהן"}


@pytest.mark.parametrize("data", [b"", b"\n\n", b"hello", b"\x00\xff\xfe"])
def test_nothing_useful(data):
    assert read(data)[0] == {}


def test_damaged_excel():
    with pytest.raises(UserError):
        read(b"PK\x03\x04 broken")
