"""Limit a listener to the recipient pages, so a public tunnel never reaches the admin API."""

import re

PARTICIPANT_ROUTES = (
    ("GET", re.compile(r"/track/[\w-]+")),
    ("GET", re.compile(r"/simulation/[\w-]+")),
    ("POST", re.compile(r"/simulation/[\w-]+/submit")),
    ("GET", re.compile(r"/training/[\w-]+")),
    ("GET", re.compile(r"/quiz/[\w-]+")),
    ("POST", re.compile(r"/quiz/[\w-]+")),
    ("GET", re.compile(r"/quiz/[\w-]+/result")),
)


def is_participant_request(method, path):
    method = "GET" if method == "HEAD" else method
    return any(method == allowed and pattern.fullmatch(path) for allowed, pattern in PARTICIPANT_ROUTES)


def participant_only(app, public_port):
    """Serve every route on other ports; on public_port, answer anything but recipient pages with 404."""

    def gate(environ, start_response):
        if str(environ.get("SERVER_PORT")) == str(public_port) and not is_participant_request(
            environ.get("REQUEST_METHOD", ""), environ.get("PATH_INFO", "")
        ):
            start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), ("Cache-Control", "no-store")])
            return [b"Not found"]
        return app(environ, start_response)

    return gate
