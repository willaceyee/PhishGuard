from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required

from app.email_inspection import InspectionLimits, NotAnEmailError, inspect_email
from app.ml.features import normalize_url
from app.ml.service import predict_url, predict_url_probabilities


detection = Blueprint("detection", __name__, url_prefix="/api/detection")

# JSON escaping (for example of line breaks) makes the request somewhat larger than
# the message itself. The exact message size is checked again after decoding.
def request_allowance(limits):
    return limits.max_bytes + limits.max_bytes // 5 + 16_384


@detection.post("/predict")
@jwt_required()
def predict():
    data = request.get_json(silent=True) or {}
    try:
        normalized_url, _ = normalize_url(data.get("url"))
        result = predict_url(normalized_url, current_app.config["ML_MODEL_PATH"])
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except FileNotFoundError:
        return jsonify(error="Detection model is not available; train it first"), 503
    return jsonify(url=normalized_url, **result)


def email_limits():
    config = current_app.config
    return InspectionLimits(
        max_bytes=config["EMAIL_INSPECTION_MAX_BYTES"],
        max_parts=config["EMAIL_INSPECTION_MAX_PARTS"],
        max_text_chars=config["EMAIL_INSPECTION_MAX_TEXT_CHARS"],
        max_headers=config["EMAIL_INSPECTION_MAX_HEADERS"],
        max_links_collected=config["EMAIL_INSPECTION_MAX_LINKS_COLLECTED"],
        max_links_analysed=config["EMAIL_INSPECTION_MAX_LINKS_ANALYSED"],
    )


def too_large(limits):
    return jsonify(error=f"The email must be {limits.max_bytes // 1000:,} KB or smaller"), 413


def submitted_email(limits):
    """Return the raw message bytes, or an error response tuple.

    Only JSON is accepted. Multipart uploads are deliberately not supported because
    the server may spool them to a temporary file on disk; the browser reads an
    .eml file itself and sends its text.
    """
    if request.content_length is None:
        return None, (jsonify(error="The request must state its length"), 411)
    if request.content_length > request_allowance(limits):
        return None, too_large(limits)
    if not request.is_json:
        return None, (jsonify(error="Send the email as JSON"), 415)
    data = request.get_json(silent=True) or {}
    value = data.get("raw")
    if not isinstance(value, str) or not value.strip():
        return None, (jsonify(error="Paste a raw email or upload an .eml file"), 400)
    raw = value.encode("utf-8", errors="replace")
    if len(raw) > limits.max_bytes:
        return None, too_large(limits)
    return raw, None


@detection.post("/email")
@jwt_required()
def inspect():
    """Inspect a raw email offline. Nothing is stored, fetched or sent."""
    limits = email_limits()
    raw, error = submitted_email(limits)
    if error:
        return error
    model_path = current_app.config["ML_MODEL_PATH"]
    try:
        result = inspect_email(
            raw,
            lambda urls: predict_url_probabilities(urls, model_path),
            limits=limits,
            trusted_authserv_ids=current_app.config["EMAIL_TRUSTED_AUTHSERV_IDS"],
        )
    except OverflowError:
        return too_large(limits)
    except NotAnEmailError as problem:
        return jsonify(error=str(problem)), 400
    except Exception as problem:  # noqa: BLE001 - never echo message content into logs
        current_app.logger.warning("Email inspection failed: %s", type(problem).__name__)
        return jsonify(error="This email could not be inspected"), 422
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response
