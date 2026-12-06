import pytest

from app.public_gate import is_participant_request, participant_only

TOKEN = "etbQNLxfkosVTfLxxV-MeGzmV_M6hHUamsDceuGgAn0"


@pytest.mark.parametrize("method,path", [
    ("GET", f"/track/{TOKEN}"), ("HEAD", f"/simulation/{TOKEN}"), ("POST", f"/simulation/{TOKEN}/submit"),
    ("GET", f"/training/{TOKEN}"), ("GET", f"/quiz/{TOKEN}"), ("POST", f"/quiz/{TOKEN}"), ("GET", f"/quiz/{TOKEN}/result"),
])
def test_recipient_pages_are_public(method, path):
    assert is_participant_request(method, path)


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/auth/login"), ("POST", "/api/auth/bootstrap"), ("GET", "/api/auth/me"),
    ("POST", "/api/auth/change-password"), ("GET", "/api/dashboard/overview"),
    ("GET", "/"), ("GET", "/static/x.css"), ("GET", "/console"), ("POST", f"/track/{TOKEN}"),
    ("GET", f"/track/{TOKEN}/../api"), ("GET", "/track/"), ("DELETE", f"/quiz/{TOKEN}"),
])
def test_everything_else_is_not_public(method, path):
    assert not is_participant_request(method, path)


def test_gate_applies_only_on_the_public_port(app):
    gated = participant_only(app, 5001)
    statuses = []

    def call(port, path):
        environ = {"SERVER_PORT": str(port), "REQUEST_METHOD": "GET", "PATH_INFO": path, "SERVER_NAME": "localhost",
                   "wsgi.url_scheme": "http", "wsgi.input": __import__("io").BytesIO(), "QUERY_STRING": ""}
        b"".join(gated(environ, lambda status, headers: statuses.append(status)))
        return statuses[-1]

    assert call(5001, "/api/dashboard/overview").startswith("404")
    assert call(5000, "/api/dashboard/overview").startswith("401")
