def test_student_menu_opens_every_page(world):
    noa = world.student()
    menu = noa.get("/student/").text
    for page in ("/student/scan", "/student/poll", "/student/comment", "/student/summaries", "/student/attendance"):
        assert f'href="{page}"' in menu
        answer = noa.get(page)
        assert answer.status_code == 200 and 'class="brand" href="/student/"' in answer.text  # the name at the top goes back to the menu
        assert world.browser().get(page).status_code == 302


def test_lecturer_menu_opens_the_current_class(world):
    dana = world.lecturer()
    assert "In class now" not in dana.get("/lecturer/").text
    session = world.start(dana)
    menu = dana.get("/lecturer/").text
    for page in ("/projector", "", "/photo", "/polls", "/comments", "/summary"):
        address = f"/lecturer/sessions/{session}{page}"
        assert f'href="{address}"' in menu
        answer = dana.get(address)
        assert answer.status_code == 200 and (page == "/projector" or 'class="brand" href="/lecturer/"' in answer.text)
    dana.post(f"/lecturer/sessions/{session}/close")
    assert "In class now" not in dana.get("/lecturer/").text


def test_name_at_the_top_follows_the_page_when_one_browser_has_both_accounts(world):
    both = world.lecturer()
    world.student(client=both)
    assert 'class="brand" href="/student/"' in both.get("/student/").text
    assert 'class="brand" href="/lecturer/"' in both.get("/lecturer/").text
