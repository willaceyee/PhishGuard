"""Email inspection tests.

Every message here is a synthetic fixture built from reserved `.test` and
`example` domains. The fixtures test the software only; they say nothing about
detection performance.
"""

import json
import logging
import smtplib
import socket

import pytest

from app import detection as detection_module
from app.email_inspection import InspectionLimits, NotAnEmailError, inspect_email
from app.extensions import db
from app.models import Admin, Campaign, QuizResult, TrackingEvent, User


def fake_prediction(calls=None):
    def predict(urls):
        if calls is not None:
            calls.extend(urls)
        return [{
            "prediction": "phishing" if "login" in url else "legitimate",
            "phishing_probability": 0.81 if "login" in url else 0.2,
            "threshold": 0.5,
        } for url in urls]
    return predict


def unavailable_model(urls):
    raise FileNotFoundError("model missing")


FULL_MESSAGE = b"""Return-Path: <bounce@mailer.test>
Received: from relay.mailer.test by mx.org.test; Mon, 30 Nov 2026 09:12:00 +0800
Received: from out.mailer.test by relay.mailer.test; Mon, 30 Nov 2026 01:11:58 +0000
Authentication-Results: mx.org.test; spf=pass smtp.mailfrom=mailer.test; dkim=none; dmarc=fail header.from=examp1e.test
DKIM-Signature: v=1; a=rsa-sha256; d=mailer.test; s=sel1; bh=x; b=y
From: "support@bank.example" <helpdesk@examp1e.test>
Reply-To: reset@another.test
Subject: =?utf-8?q?Action_required=3A_password_expires_today?=
Date: Mon, 30 Nov 2026 09:12:00 +0800
Message-ID: <abc123@mailer.test>
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary="outer"

--outer
Content-Type: text/html; charset=utf-8

<html><head><title>t</title><script>document.title='ran'</script></head>
<body><p>Your account will be suspended. Act now!</p>
<a href="https://examp1e-login.test/verify">www.bank.example</a>
<a href="mailto:help@bank.example">Email us</a>
<a href="javascript:alert(1)">Run</a>
<a href="data:text/html,hi">Data</a>
<a href="#top">Top</a>
<img src="https://tracker.test/pixel.gif">
<a href="http://192.0.2.5/login">here</a>
</body></html>
--outer
Content-Type: application/octet-stream; name="invoice.pdf.exe"
Content-Disposition: attachment; filename="invoice.pdf.exe"
Content-Transfer-Encoding: base64

TVqQAAMAAAAEAAAA//8AALgAAAAAAAAAQAAAAAAAAAAA
--outer--
"""

PLAIN_MESSAGE = b"""From: Payroll Team <payroll@corp.example>
To: staff@corp.example
Subject: Monthly newsletter
Date: Tue, 01 Dec 2026 08:00:00 +0000
Content-Type: text/plain; charset=utf-8

Hello team, see https://intranet.corp.example/news for this month's update.
"""


def codes(result):
    return {item["code"] for item in result["indicators"]}


def unavailable_codes(result):
    return {item["code"] for item in result["unavailable"]}


# Parser -----------------------------------------------------------------------

def test_parses_sender_reply_to_return_path_subject_and_date():
    result = inspect_email(FULL_MESSAGE, fake_prediction())
    headers = result["headers"]
    assert headers["from"] == {"display_name": "support@bank.example", "address": "helpdesk@examp1e.test", "domain": "examp1e.test"}
    assert headers["reply_to"] == ["reset@another.test"]
    assert headers["return_path"] == "bounce@mailer.test"
    assert headers["subject"] == "Action required: password expires today"
    assert headers["date"] == "Mon, 30 Nov 2026 09:12:00 +0800"
    assert headers["message_id_domain"] == "mailer.test"
    assert headers["received_count"] == 2
    assert headers["received_timezone_offsets"] == ["+0000", "+0800"]


def test_result_is_labelled_partial_without_an_overall_email_score():
    result = inspect_email(FULL_MESSAGE, fake_prediction())
    assert result["partial_implementation"] is True
    assert result["analysis_type"] == "email_inspection"
    assert result["email_model"]["available"] is False
    flat = json.dumps({key: value for key, value in result.items() if key != "links"})
    assert "confidence" not in flat and "probability" not in flat and "score" not in flat
    for indicator in result["indicators"]:
        assert set(indicator) == {"code", "kind", "text"}
        assert "%" not in indicator["text"]


def test_authentication_results_are_claims_not_verification():
    result = inspect_email(FULL_MESSAGE, fake_prediction())
    auth = result["authentication"]
    assert {(item["method"], item["result"]) for item in auth["results"]} == {("spf", "pass"), ("dkim", "none"), ("dmarc", "fail")}
    assert all(item["trust"] == "claimed" for item in auth["results"])
    assert auth["summary"]["dmarc"] == {"status": "claimed", "results": ["fail"]}
    assert auth["dkim_signatures"] == [{"domain": "mailer.test", "selector": "sel1"}]
    assert "not independently verified" in auth["note"]
    claim = next(item for item in result["indicators"] if item["code"] == "claimed_auth_fail")
    assert "claims" in claim["text"] and "has not verified" in claim["text"]
    assert "verified" not in json.dumps(auth["summary"])


def test_missing_authentication_headers_mean_unknown_not_failure():
    result = inspect_email(PLAIN_MESSAGE, fake_prediction())
    assert result["authentication"]["summary"] == {
        method: {"status": "unknown", "results": []} for method in ("spf", "dkim", "dmarc")
    }
    assert "claimed_auth_fail" not in codes(result)
    assert {"no_authentication_results", "no_received_headers"} <= unavailable_codes(result)


def test_forged_lower_header_is_never_trusted_even_with_a_trusted_id():
    message = b"""Authentication-Results: mx.org.test; spf=fail smtp.mailfrom=x.test
Received: from relay.test by mx.org.test; Mon, 30 Nov 2026 09:12:00 +0000
Authentication-Results: mx.org.test; spf=pass smtp.mailfrom=x.test
From: a@x.test
Subject: hi

body
"""
    trusted = inspect_email(message, fake_prediction(), trusted_authserv_ids=("mx.org.test",))
    trust_by_result = {item["result"]: item["trust"] for item in trusted["authentication"]["results"]}
    assert trust_by_result == {"fail": "reported_by_trusted_server", "pass": "claimed"}
    untrusted = inspect_email(message, fake_prediction())
    assert {item["trust"] for item in untrusted["authentication"]["results"]} == {"claimed"}


def test_reply_to_difference_is_an_indicator_worded_as_not_proof():
    result = inspect_email(FULL_MESSAGE, fake_prediction())
    reply = next(item for item in result["indicators"] if item["code"] == "reply_to_domain_mismatch")
    assert reply["kind"] == "indicator"
    assert "also normal" in reply["text"]
    return_path = next(item for item in result["indicators"] if item["code"] == "return_path_domain_mismatch")
    assert return_path["kind"] == "information"


def test_same_organisation_subdomains_are_not_flagged():
    message = b"""From: News <news@corp.example>
Reply-To: replies@mail.corp.example
Return-Path: <bounce@bounces.corp.example>
Subject: Update

Nothing urgent.
"""
    result = inspect_email(message, fake_prediction())
    assert not codes(result) & {"reply_to_domain_mismatch", "return_path_domain_mismatch", "display_name_address_mismatch"}


def test_message_indicators_and_characteristics():
    result = inspect_email(FULL_MESSAGE, fake_prediction())
    assert {"display_name_address_mismatch", "urgency_language", "link_text_domain_mismatch",
            "ip_or_shortener_link", "risky_attachment_name", "html_only"} <= codes(result)
    assert {"account will be suspended", "act now", "action required", "password expires"} <= set(result["message"]["urgency_phrases"])
    assert result["message"]["has_html"] is True and result["message"]["has_plain_text"] is False
    assert result["message"]["remote_images_not_loaded"] == 1
    assert {"attachments_not_opened", "remote_images_not_loaded"} <= unavailable_codes(result)


def test_attachments_are_listed_but_never_decoded(monkeypatch):
    original = __import__("email.message", fromlist=["Message"]).Message.get_payload

    def guarded(self, i=None, decode=False):
        if decode and self.get_content_disposition() == "attachment":
            raise AssertionError("attachment payload was decoded")
        return original(self, i, decode)

    monkeypatch.setattr("email.message.Message.get_payload", guarded)
    result = inspect_email(FULL_MESSAGE, fake_prediction())
    assert result["message"]["attachments"] == [{
        "filename": "invoice.pdf.exe", "content_type": "application/octet-stream",
        "encoded_size_bytes": 44, "opened": False,
    }]


def test_html_script_text_is_ignored_and_never_executed():
    result = inspect_email(FULL_MESSAGE, fake_prediction())
    assert "document.title" not in json.dumps(result)


def test_only_http_and_https_links_reach_the_url_model():
    calls = []
    result = inspect_email(FULL_MESSAGE, fake_prediction(calls))
    assert calls == ["https://examp1e-login.test/verify", "http://192.0.2.5/login"]
    skipped = {item["reason"]: item["count"] for item in result["links"]["skipped"]}
    assert skipped == {"data": 1, "javascript": 1, "mailto": 1, "relative_or_fragment": 1}
    first = result["links"]["results"][0]
    assert first["prediction"] == "phishing" and first["phishing_probability"] == 0.81
    assert first["display_text_domain"] == "www.bank.example"
    assert "top_factors" not in first


def test_url_model_unavailable_is_reported_without_predictions():
    result = inspect_email(FULL_MESSAGE, unavailable_model)
    assert result["url_model"]["available"] is False
    assert result["links"]["analysed"] == 0
    assert all("prediction" not in link for link in result["links"]["results"])
    assert "url_model_unavailable" in unavailable_codes(result)
    assert "link_text_domain_mismatch" in codes(result)


def test_link_limits_truncate_and_count():
    links = "\n".join(f"https://site{index}.example/page" for index in range(40))
    message = f"From: a@x.test\nSubject: links\n\n{links}\n".encode()
    calls = []
    result = inspect_email(message, fake_prediction(calls), limits=InspectionLimits(max_links_collected=30, max_links_analysed=5))
    assert len(calls) == 5
    assert result["links"]["found"] == 40
    assert len(result["links"]["results"]) == 5
    assert {"links_not_analysed", "link_collection_limit"} <= unavailable_codes(result)


def test_part_header_and_text_limits():
    parts = "".join(f"--b\nContent-Type: text/plain\n\npart {index}\n" for index in range(10))
    message = f"From: a@x.test\nSubject: many\nContent-Type: multipart/mixed; boundary=b\n\n{parts}--b--\n".encode()
    result = inspect_email(message, fake_prediction(), limits=InspectionLimits(max_parts=4))
    assert "part_limit_reached" in unavailable_codes(result)

    many_headers = "".join(f"X-Test-{index}: value\n" for index in range(20))
    result = inspect_email(f"From: a@x.test\nSubject: s\n{many_headers}\nbody".encode(), fake_prediction(), limits=InspectionLimits(max_headers=5))
    assert "header_limit_reached" in unavailable_codes(result)

    result = inspect_email(b"From: a@x.test\nSubject: s\n\n" + b"word " * 1000, fake_prediction(), limits=InspectionLimits(max_text_chars=100))
    assert "text_truncated" in unavailable_codes(result)

    with pytest.raises(OverflowError):
        inspect_email(b"From: a@x.test\n\n" + b"x" * 200, fake_prediction(), limits=InspectionLimits(max_bytes=100))


@pytest.mark.parametrize("message", [
    # Multipart with no closing boundary and an undeclared boundary parameter.
    b"From: a@x.test\nSubject: broken\nContent-Type: multipart/mixed\n\n--zz\nContent-Type: text/plain\n\nhello",
    # Invalid base64 and an unknown charset.
    b"From: a@x.test\nSubject: bad\nContent-Type: text/plain; charset=not-a-charset\nContent-Transfer-Encoding: base64\n\n@@@not base64@@@",
    # Raw 8-bit bytes in headers and malformed encoded words.
    b"From: \xff\xfe <a@x.test>\nSubject: =?bogus?Q?broken?=\nDate: not a date\n\nbody \xe9",
    # Header block without a blank line before the body.
    b"From: a@x.test\nSubject: no separator\nthis line is not a header",
])
def test_malformed_messages_are_handled_predictably(message):
    result = inspect_email(message, fake_prediction())
    assert result["analysis_type"] == "email_inspection"
    assert isinstance(result["parse_defects"], list)


def test_malformed_message_reports_defects():
    message = b"From: a@x.test\nSubject: broken\nContent-Type: multipart/mixed\n\n--zz\nContent-Type: text/plain\n\nhello"
    assert inspect_email(message, fake_prediction())["parse_defects"]


def test_missing_fields_are_unknown_not_errors():
    result = inspect_email(b"Subject: only a subject\n\nbody", fake_prediction())
    assert result["headers"]["from"] == {"display_name": None, "address": None, "domain": None}
    assert {"missing_from", "missing_date"} <= unavailable_codes(result)
    assert "reply_to_domain_mismatch" not in codes(result)


@pytest.mark.parametrize("text", [b"just some words", b"https://example.test only a link", b"   \n  "])
def test_text_without_email_headers_is_rejected(text):
    with pytest.raises(NotAnEmailError):
        inspect_email(text, fake_prediction())


def test_batched_link_predictions_match_the_single_url_endpoint(tmp_path):
    """The batch path must use the same frozen model, features and threshold."""
    from app.ml.prepare_demo_data import write_demo_dataset
    from app.ml.service import load_bundle, predict_url, predict_url_probabilities
    from app.ml.train import train_model

    dataset, model_path = tmp_path / "urls.csv", tmp_path / "model.joblib"
    write_demo_dataset(dataset, samples_per_class=30)
    train_model(dataset, model_path, tmp_path / "metrics.json")
    load_bundle.cache_clear()
    urls = ["https://examp1e-login.test/verify", "http://192.0.2.5/login", "https://www.example.com/help"]
    batch = predict_url_probabilities(urls, model_path)
    for url, result in zip(urls, batch, strict=True):
        single = predict_url(url, model_path)
        assert result == {key: single[key] for key in ("prediction", "phishing_probability", "threshold")}
    assert predict_url_probabilities([], model_path) == []


# API --------------------------------------------------------------------------

@pytest.fixture()
def fake_url_model(monkeypatch):
    calls = []
    monkeypatch.setattr(detection_module, "predict_url_probabilities", lambda urls, path: fake_prediction(calls)(urls))
    return calls


def post_email(client, headers, raw):
    return client.post("/api/detection/email", json={"raw": raw}, headers=headers)


def test_email_inspection_requires_authentication(client):
    assert post_email(client, {}, PLAIN_MESSAGE.decode()).status_code == 401


def test_email_inspection_api_returns_separated_sections(client, auth_headers, fake_url_model):
    response = post_email(client, auth_headers, FULL_MESSAGE.decode())
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.get_json()
    assert {"email_model", "url_model", "links", "indicators", "unavailable", "authentication", "headers"} <= set(body)
    assert body["email_model"]["available"] is False
    assert body["url_model"]["available"] is True
    assert fake_url_model == ["https://examp1e-login.test/verify", "http://192.0.2.5/login"]


def test_email_inspection_reports_missing_url_model(app, client, auth_headers, tmp_path):
    app.config["ML_MODEL_PATH"] = str(tmp_path / "missing.joblib")
    response = post_email(client, auth_headers, FULL_MESSAGE.decode())
    assert response.status_code == 200
    body = response.get_json()
    assert body["url_model"]["available"] is False
    assert "url_model_unavailable" in unavailable_codes(body)


def test_email_inspection_rejects_bad_input(client, auth_headers, fake_url_model):
    assert post_email(client, auth_headers, "plain words, no headers").status_code == 400
    assert post_email(client, auth_headers, "").status_code == 400
    assert client.post("/api/detection/email", json={"raw": 5}, headers=auth_headers).status_code == 400
    response = client.post("/api/detection/email", data="From: a@x.test\n\nbody", content_type="text/plain", headers=auth_headers)
    assert response.status_code == 415
    response = client.post("/api/detection/email", data={"raw": "From: a@x.test\n\nbody"}, headers=auth_headers)
    assert response.status_code == 415


def test_email_inspection_enforces_the_size_limit(app, client, auth_headers, fake_url_model):
    app.config["EMAIL_INSPECTION_MAX_BYTES"] = 2_000
    response = post_email(client, auth_headers, "From: a@x.test\nSubject: s\n\n" + "x" * 2_100)
    assert response.status_code == 413
    response = post_email(client, auth_headers, "From: a@x.test\nSubject: s\n\n" + "x" * 50_000)
    assert response.status_code == 413
    assert fake_url_model == []


def test_inspection_stores_nothing_and_makes_no_network_or_smtp_calls(app, client, auth_headers, fake_url_model, monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network or SMTP access attempted")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(smtplib, "SMTP", blocked)
    monkeypatch.setattr(smtplib, "SMTP_SSL", blocked)
    models = (Admin, User, Campaign, TrackingEvent, QuizResult)
    before = {model.__name__: db.session.query(model).count() for model in models}

    assert post_email(client, auth_headers, FULL_MESSAGE.decode()).status_code == 200

    after = {model.__name__: db.session.query(model).count() for model in models}
    assert before == after


def test_failures_never_log_message_content(app, client, auth_headers, monkeypatch, caplog):
    secret = "Private salary details for Jordan"

    def explode(raw, *args, **kwargs):
        raise RuntimeError(raw.decode())

    monkeypatch.setattr(detection_module, "inspect_email", explode)
    with caplog.at_level(logging.DEBUG):
        response = post_email(client, auth_headers, f"From: a@x.test\nSubject: s\n\n{secret}")
    assert response.status_code == 422
    assert secret not in response.get_data(as_text=True)
    assert secret not in caplog.text
    assert "RuntimeError" in caplog.text
