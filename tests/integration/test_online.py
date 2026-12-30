import pytest

from wsgi import online_app

CODE = "a-long-lecturer-code"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("SECRET_KEY", "DATABASE", "PUBLIC_URL", "STUDENT_DOMAIN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LECTURER_CODE", CODE)


def start(folder, code=CODE):
    return online_app({"LECTURER_CODE": code, "RAILWAY_VOLUME_MOUNT_PATH": str(folder)})


def sign_up(client, code=CODE, **options):
    form = {"name": "Dana Levi", "login": "dana@example.com", "password": "password1", "code": code}
    return client.post("/lecturer/signup", data=form, **options)


@pytest.mark.parametrize("settings", [{}, {"LECTURER_CODE": "short"}, {"LECTURER_CODE": CODE},
                                      {"LECTURER_CODE": CODE, "RAILWAY_VOLUME_MOUNT_PATH": "/no/such/folder"}])
def test_refuses_to_start_when_a_setting_is_missing(settings):
    with pytest.raises(SystemExit):
        online_app(settings)


def test_lecturer_code_is_required(tmp_path):
    client = start(tmp_path).test_client()
    assert sign_up(client, code="wrong").status_code == 400
    assert sign_up(client).status_code == 302


def test_accounts_and_logins_survive_an_update(tmp_path):
    client = start(tmp_path).test_client()
    cookie = sign_up(client).headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie
    after = start(tmp_path).test_client(use_cookies=False)  # a new version starts with the same volume
    assert after.get("/lecturer/", headers={"Cookie": cookie.split(";")[0]}).status_code == 200


def test_qr_code_uses_the_public_https_address(tmp_path):
    client = start(tmp_path).test_client()
    site = {"base_url": "http://demo.up.railway.app"}  # what the app receives from the proxy
    sign_up(client, **site)
    course = client.post("/lecturer/courses", data={"name": "OOP"}, **site).location
    projector = client.post(course + "/start", **site).location
    assert "https://demo.up.railway.app" in client.get(projector, **site).text


def test_wrong_passwords_block_one_visitor_not_everybody(tmp_path):
    app = start(tmp_path)
    sign_up(app.test_client())

    def log_in(address, password):
        return app.test_client().post("/lecturer/login", data={"login": "dana@example.com", "password": password},
                                      headers={"X-Real-IP": address})
    for _ in range(5):
        log_in("1.1.1.1", "wrong")
    assert "Too many attempts" in log_in("1.1.1.1", "password1").text
    assert log_in("2.2.2.2", "password1").status_code == 302
