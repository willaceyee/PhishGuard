"""Offline inspection of a raw email message.

This module is a *partial* implementation of the CP1 email-detection requirement:
it parses a message, lists rule-based indicators and hands HTTP(S) links to the
existing URL model. It is not a trained email classifier and never produces an
overall email score.

Safety rules enforced here:
- Pure functions: no database access, no network access, no email sending.
- Attachments are listed from their MIME headers only; they are never decoded.
- HTML is tokenised with the standard library parser; nothing is rendered,
  executed or fetched.
- Authentication headers are reported as claims written in the message, never as
  verified results.
"""

import ipaddress
import re
from dataclasses import dataclass, field
from email import message_from_bytes
from email.header import decode_header, make_header
from email.utils import getaddresses, parseaddr, parsedate_tz
from html.parser import HTMLParser
from urllib.parse import urlsplit

from app.ml.features import KNOWN_SHORTENERS, normalize_url


@dataclass(frozen=True)
class InspectionLimits:
    max_bytes: int = 1_000_000
    max_parts: int = 100
    max_text_chars: int = 200_000
    max_headers: int = 300
    max_links_collected: int = 500
    max_links_analysed: int = 25


@dataclass
class _Collected:
    links: list = field(default_factory=list)
    seen: set = field(default_factory=set)
    skipped: dict = field(default_factory=dict)
    over_limit: int = 0


class NotAnEmailError(ValueError):
    """Raised when the input has no recognisable email header block."""


EMAIL_HEADER_NAMES = {
    "from", "to", "cc", "subject", "date", "message-id", "received", "reply-to",
    "return-path", "sender", "mime-version", "content-type", "delivered-to",
}

URGENCY_PHRASES = (
    "urgent", "immediately", "act now", "action required", "within 24 hours",
    "within 48 hours", "expires today", "account suspended", "account will be suspended",
    "account will be closed", "account has been locked", "verify your account",
    "confirm your password", "unusual activity", "suspicious activity", "final notice",
    "last warning", "password expires", "payment overdue", "limited time",
)

RISKY_ATTACHMENT_EXTENSIONS = (
    ".exe", ".scr", ".js", ".jse", ".vbs", ".vbe", ".bat", ".cmd", ".com", ".pif",
    ".msi", ".hta", ".html", ".htm", ".iso", ".img", ".lnk", ".jar", ".ps1", ".wsf",
    ".docm", ".xlsm", ".pptm",
)

AUTH_METHODS = ("spf", "dkim", "dmarc")
FAILING_RESULTS = {"fail", "softfail", "permerror"}
URL_PATTERN = re.compile(r"https?://[^\s<>\"'(){}\[\]]+", re.IGNORECASE)
DOMAIN_IN_TEXT = re.compile(
    r"(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,63}(?=[/\s:>\"')]|$)", re.IGNORECASE
)
MAX_FIELD_CHARS = 500


def _clip(value, limit=MAX_FIELD_CHARS):
    if value is None:
        return None
    value = str(value).replace("\x00", "")
    return value if len(value) <= limit else value[:limit] + "…"


def _decode_header_value(value):
    """Decode RFC 2047 encoded words; fall back to the raw text when malformed."""
    if value is None:
        return None
    text = str(value)
    try:
        text = str(make_header(decode_header(text)))
    except (ValueError, LookupError, UnicodeError, TypeError):
        pass
    return " ".join(text.split())


def _domain_of(address):
    if not address or "@" not in address:
        return None
    domain = address.rsplit("@", 1)[1].strip().strip(">").lower().rstrip(".")
    return domain or None


def _related(first, second):
    """True when two domains are equal or one is a subdomain of the other."""
    if not first or not second:
        return True
    return first == second or first.endswith("." + second) or second.endswith("." + first)


def _host_of(url):
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".") or None
    except ValueError:
        return None


def _is_ip(host):
    try:
        ipaddress.ip_address((host or "").strip("[]"))
        return True
    except ValueError:
        return False


class _HtmlScanner(HTMLParser):
    """Collect visible text, anchors and remote images without rendering anything."""

    SKIPPED_TEXT_TAGS = {"script", "style", "head", "title", "noscript", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.anchors = []
        self.remote_images = 0
        self._skip_depth = 0
        self._anchor = None

    def handle_starttag(self, tag, attrs):
        attributes = {name.lower(): (value or "") for name, value in attrs}
        if tag in self.SKIPPED_TEXT_TAGS:
            self._skip_depth += 1
        elif tag == "a" and "href" in attributes:
            self._anchor = {"href": attributes["href"].strip(), "text": []}
        elif tag == "img" and attributes.get("src", "").lower().startswith(("http://", "https://", "//")):
            self.remote_images += 1

    def handle_endtag(self, tag):
        if tag in self.SKIPPED_TEXT_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif tag == "a" and self._anchor is not None:
            self.anchors.append({"href": self._anchor["href"], "text": " ".join("".join(self._anchor["text"]).split())})
            self._anchor = None

    def handle_data(self, data):
        if self._skip_depth:
            return
        self.text.append(data)
        if self._anchor is not None:
            self._anchor["text"].append(data)


def _header_items(message, limits, unavailable):
    items = []
    for index, (name, value) in enumerate(message.items()):
        if index >= limits.max_headers:
            unavailable.append({
                "code": "header_limit_reached",
                "text": f"Only the first {limits.max_headers} headers were inspected.",
            })
            break
        items.append((name.lower(), str(value)))
    return items


def _first(items, name):
    for key, value in items:
        if key == name:
            return value
    return None


def _all(items, name):
    return [value for key, value in items if key == name]


def _parse_auth_results(items, trusted_ids):
    results = []
    first_auth_index = next((index for index, (key, _) in enumerate(items) if key == "authentication-results"), None)
    for index, (key, value) in enumerate(items):
        if key not in {"authentication-results", "arc-authentication-results"} or len(results) >= 30:
            continue
        segments = [segment.strip() for segment in _decode_header_value(value).split(";")]
        if key == "arc-authentication-results" and segments and segments[0].lower().startswith("i="):
            segments = segments[1:]
        if not segments:
            continue
        authserv_id = segments[0].split()[0].lower() if segments[0] else ""
        trusted = (
            key == "authentication-results" and index == first_auth_index
            and bool(authserv_id) and authserv_id in trusted_ids
        )
        for segment in segments[1:]:
            match = re.match(r"^(spf|dkim|dmarc|arc)\s*=\s*([a-z]+)", segment, re.IGNORECASE)
            if match:
                results.append({
                    "method": match.group(1).lower(),
                    "result": match.group(2).lower(),
                    "authserv_id": _clip(authserv_id, 120),
                    "source_header": "Authentication-Results" if key == "authentication-results" else "ARC-Authentication-Results",
                    "trust": "reported_by_trusted_server" if trusted else "claimed",
                })
    for value in _all(items, "received-spf")[:10]:
        words = _decode_header_value(value).split()
        if words:
            results.append({
                "method": "spf", "result": words[0].lower().strip(";"), "authserv_id": None,
                "source_header": "Received-SPF", "trust": "claimed",
            })
    return results


def _dkim_signatures(items):
    signatures = []
    for value in _all(items, "dkim-signature")[:10]:
        tags = dict(
            (part.split("=", 1)[0].strip().lower(), part.split("=", 1)[1].strip())
            for part in _decode_header_value(value).split(";") if "=" in part
        )
        signatures.append({"domain": _clip(tags.get("d"), 120), "selector": _clip(tags.get("s"), 120)})
    return signatures


def _received_offsets(items):
    offsets = []
    for value in _all(items, "received")[:50]:
        if ";" not in value:
            continue
        parsed = parsedate_tz(value.rsplit(";", 1)[1].strip())
        if parsed and parsed[9] is not None:
            offset = parsed[9]
            sign = "+" if offset >= 0 else "-"
            offsets.append(f"{sign}{abs(offset) // 3600:02d}{abs(offset) % 3600 // 60:02d}")
    return offsets


def _payload_text(part):
    payload = part.get_payload(decode=True) or b""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _add_link(collected, raw_url, source, display_text, limits):
    candidate = (raw_url or "").strip()
    if not candidate:
        return
    lowered = candidate.lower()
    scheme = lowered.split(":", 1)[0] if ":" in lowered.split("/", 1)[0] else ""
    if scheme and scheme not in {"http", "https"}:
        reason = scheme if scheme in {"mailto", "javascript", "data", "tel", "cid"} else "other_scheme"
        collected.skipped[reason] = collected.skipped.get(reason, 0) + 1
        return
    if not scheme:
        collected.skipped["relative_or_fragment"] = collected.skipped.get("relative_or_fragment", 0) + 1
        return
    candidate = candidate.rstrip(".,;:!?")
    try:
        normalized, _ = normalize_url(candidate)
    except ValueError:
        collected.skipped["invalid_url"] = collected.skipped.get("invalid_url", 0) + 1
        return
    if normalized in collected.seen:
        return
    if len(collected.links) >= limits.max_links_collected:
        collected.over_limit += 1
        return
    collected.seen.add(normalized)
    collected.links.append({"url": normalized, "source": source, "display_text": _clip(display_text, 200)})


def _scan_body(message, limits, unavailable, defects):
    body = {"plain": [], "html_text": [], "anchors": [], "remote_images": 0,
            "has_plain_text": False, "has_html": False, "html_chars": 0, "plain_chars": 0}
    attachments = []
    remaining = limits.max_text_chars
    truncated = False
    parts_seen = 0
    for part in message.walk():
        parts_seen += 1
        if parts_seen > limits.max_parts:
            unavailable.append({
                "code": "part_limit_reached",
                "text": f"Only the first {limits.max_parts} MIME parts were inspected.",
            })
            break
        defects.extend(type(defect).__name__ for defect in getattr(part, "defects", []))
        if part.is_multipart():
            continue
        content_type = part.get_content_type()
        disposition = part.get_content_disposition()
        try:
            filename = part.get_filename()
        except (ValueError, LookupError, UnicodeError):
            filename = "(unreadable file name)"
        if disposition == "attachment" or filename or content_type not in {"text/plain", "text/html"}:
            if content_type == "message/rfc822":
                continue
            encoded = part.get_payload(decode=False)
            attachments.append({
                "filename": _clip(_decode_header_value(filename), 200) if filename else None,
                "content_type": _clip(content_type, 120),
                "encoded_size_bytes": len(encoded) if isinstance(encoded, str) else 0,
                "opened": False,
            })
            continue
        if remaining <= 0:
            truncated = True
            continue
        text = _payload_text(part)
        if len(text) > remaining:
            text, truncated = text[:remaining], True
        remaining -= len(text)
        if content_type == "text/plain":
            body["has_plain_text"] = True
            body["plain_chars"] += len(text)
            body["plain"].append(text)
        else:
            body["has_html"] = True
            body["html_chars"] += len(text)
            scanner = _HtmlScanner()
            try:
                scanner.feed(text)
                scanner.close()
            except (AssertionError, ValueError):
                defects.append("HtmlParseError")
            body["html_text"].append(" ".join("".join(scanner.text).split()))
            body["anchors"].extend(scanner.anchors)
            body["remote_images"] += scanner.remote_images
    if truncated:
        unavailable.append({
            "code": "text_truncated",
            "text": f"Only the first {limits.max_text_chars:,} characters of message text were inspected.",
        })
    return body, attachments


def _indicator(code, text, kind="indicator"):
    return {"code": code, "kind": kind, "text": text}


def inspect_email(raw, url_predictor, *, limits=None, trusted_authserv_ids=()):
    """Inspect raw RFC 5322 bytes.

    ``url_predictor(urls)`` receives a list of normalised URLs and returns one URL-model
    result per URL. It raises ``FileNotFoundError``, ``ValueError`` or ``OSError`` when the
    model is unavailable."""
    limits = limits or InspectionLimits()
    if isinstance(raw, str):
        raw = raw.encode("utf-8", errors="replace")
    if len(raw) > limits.max_bytes:
        raise OverflowError("Email exceeds the size limit")
    if not raw.strip():
        raise NotAnEmailError("The email is empty")

    message = message_from_bytes(raw.lstrip(b"\r\n"))
    unavailable = []
    defects = [type(defect).__name__ for defect in message.defects]
    items = _header_items(message, limits, unavailable)
    if not any(name in EMAIL_HEADER_NAMES for name, _ in items):
        raise NotAnEmailError("This does not look like a raw email with headers")

    trusted_ids = {value.strip().lower() for value in trusted_authserv_ids if value.strip()}

    from_raw = _decode_header_value(_first(items, "from"))
    from_name, from_address = parseaddr(from_raw or "")
    from_domain = _domain_of(from_address)
    reply_to = [address for _, address in getaddresses([_decode_header_value(value) for value in _all(items, "reply-to")]) if address]
    return_path = parseaddr(_decode_header_value(_first(items, "return-path")) or "")[1] or None
    sender = parseaddr(_decode_header_value(_first(items, "sender")) or "")[1] or None
    subject = _decode_header_value(_first(items, "subject"))
    message_id = _decode_header_value(_first(items, "message-id"))
    received_offsets = _received_offsets(items)
    received_count = len(_all(items, "received"))

    auth_results = _parse_auth_results(items, trusted_ids)
    summary = {}
    for method in AUTH_METHODS:
        found = [result for result in auth_results if result["method"] == method]
        summary[method] = {
            "status": "unknown" if not found else (
                "reported_by_trusted_server"
                if any(result["trust"] == "reported_by_trusted_server" for result in found)
                else "claimed"
            ),
            "results": sorted({result["result"] for result in found}),
        }

    body, attachments = _scan_body(message, limits, unavailable, defects)
    plain_text = "\n".join(body["plain"])
    html_text = "\n".join(body["html_text"])
    searchable = " ".join(filter(None, [subject, plain_text, html_text])).lower()

    collected = _Collected()
    for anchor in body["anchors"]:
        _add_link(collected, anchor["href"], "html_href", anchor["text"], limits)
    for source, text in (("plain_text", plain_text), ("html_text", html_text)):
        for match in URL_PATTERN.finditer(text):
            _add_link(collected, match.group(0), source, None, limits)

    indicators = []
    information = []
    for address in reply_to:
        domain = _domain_of(address)
        if domain and from_domain and not _related(domain, from_domain):
            indicators.append(_indicator(
                "reply_to_domain_mismatch",
                f"Replies would go to {domain}, not the sender's domain {from_domain}. This is common in "
                "phishing, but also normal for mailing lists, help desks and bulk-mail services.",
            ))
            break
    return_domain = _domain_of(return_path)
    if return_domain and from_domain and not _related(return_domain, from_domain):
        information.append(_indicator(
            "return_path_domain_mismatch",
            f"Bounces go to {return_domain}, not {from_domain}. This is often normal when an "
            "organisation uses a mailing service.", "information",
        ))
    name_domain = next((match.group(0).split("//")[-1].lower() for match in DOMAIN_IN_TEXT.finditer(from_name or "")), None)
    if name_domain and from_domain and not _related(name_domain.split("@")[-1], from_domain):
        indicators.append(_indicator(
            "display_name_address_mismatch",
            f"The sender's display name mentions {name_domain.split('@')[-1]}, but the actual address "
            f"is at {from_domain}.",
        ))
    phrases = [phrase for phrase in URGENCY_PHRASES if re.search(rf"(?<![a-z]){re.escape(phrase)}(?![a-z])", searchable)]
    if phrases:
        indicators.append(_indicator(
            "urgency_language",
            "Pressure or urgency wording found: " + ", ".join(f"“{phrase}”" for phrase in phrases[:10]) + ".",
        ))
    for link in collected.links:
        text_match = DOMAIN_IN_TEXT.search(link["display_text"] or "")
        if not text_match:
            continue
        text_host = _host_of(text_match.group(0) if "://" in text_match.group(0) else "http://" + text_match.group(0))
        link_host = _host_of(link["url"])
        if text_host and link_host and not _related(text_host, link_host):
            link["display_text_domain"] = text_host
            indicators.append(_indicator(
                "link_text_domain_mismatch",
                f"A link shows {text_host} as its text but actually points to {link_host}.",
            ))
            break
    hosts = [_host_of(link["url"]) for link in collected.links]
    if any(_is_ip(host) for host in hosts) or any(host in KNOWN_SHORTENERS for host in hosts):
        indicators.append(_indicator(
            "ip_or_shortener_link",
            "At least one link uses a raw IP address or a link-shortening service, which hides the real destination.",
        ))
    if body["has_html"] and not body["has_plain_text"]:
        information.append(_indicator(
            "html_only", "The message has an HTML version only, with no plain-text version.", "information",
        ))
    risky = [item["filename"] for item in attachments if item["filename"] and (
        item["filename"].lower().endswith(RISKY_ATTACHMENT_EXTENSIONS)
        or re.search(r"\.[a-z0-9]{2,4}\.[a-z0-9]{2,4}$", item["filename"].lower())
    )]
    if risky:
        indicators.append(_indicator(
            "risky_attachment_name",
            "Attachment name with a risky or double file extension: " + ", ".join(risky[:5]) + ". The file was not opened.",
        ))
    failed = sorted({result["method"].upper() for result in auth_results if result["result"] in FAILING_RESULTS})
    if failed:
        indicators.append(_indicator(
            "claimed_auth_fail",
            f"The message claims that {', '.join(failed)} failed. PhishGuard has not verified this claim.",
        ))
    if len(set(received_offsets)) > 1:
        information.append(_indicator(
            "received_timezones",
            f"Transmission headers use {len(set(received_offsets))} different time-zone offsets. "
            "This is normal when mail passes through servers in different regions.", "information",
        ))

    url_model = {"available": True, "reason": None}
    analysed = [dict(link) for link in collected.links[:limits.max_links_analysed]]
    if analysed:
        try:
            predictions = url_predictor([link["url"] for link in analysed])
        except (FileNotFoundError, ValueError, OSError):
            url_model = {"available": False, "reason": "The URL detection model is not available on this server."}
        else:
            for entry, result in zip(analysed, predictions, strict=True):
                entry.update({
                    "prediction": result["prediction"],
                    "phishing_probability": result["phishing_probability"],
                    "threshold": result.get("threshold"),
                })
    if not collected.links:
        url_model = {**url_model, "reason": url_model["reason"] or "No HTTP or HTTPS links were found."}

    if not auth_results:
        unavailable.append({"code": "no_authentication_results", "text": "The message has no authentication results, so SPF, DKIM and DMARC are unknown. Missing results are not failures."})
    if not received_count:
        unavailable.append({"code": "no_received_headers", "text": "There are no Received headers, so the transmission path and time-zone check are unavailable."})
    for header_name, value in (("From", from_address), ("Subject", subject), ("Date", _first(items, "date"))):
        if not value:
            unavailable.append({"code": f"missing_{header_name.lower()}", "text": f"The message has no {header_name} header."})
    if attachments:
        unavailable.append({"code": "attachments_not_opened", "text": f"{len(attachments)} attachment(s) were listed but not opened or scanned."})
    if body["remote_images"]:
        unavailable.append({"code": "remote_images_not_loaded", "text": f"{body['remote_images']} remote image(s) were not loaded."})
    if len(collected.links) > limits.max_links_analysed:
        unavailable.append({"code": "links_not_analysed", "text": f"{len(collected.links) - limits.max_links_analysed} more link(s) were found but not sent to the URL model (limit {limits.max_links_analysed})."})
    if collected.over_limit:
        unavailable.append({"code": "link_collection_limit", "text": f"More than {limits.max_links_collected} links were found; the rest were not collected."})
    if not url_model["available"]:
        unavailable.append({"code": "url_model_unavailable", "text": url_model["reason"]})

    total_chars = body["html_chars"] + body["plain_chars"]
    return {
        "analysis_type": "email_inspection",
        "partial_implementation": True,
        "email_model": {
            "available": False,
            "reason": "No trained email model is installed. This inspection is not an email classifier.",
        },
        "headers": {
            "from": {"display_name": _clip(from_name, 200) or None, "address": _clip(from_address, 320) or None, "domain": from_domain},
            "reply_to": [_clip(address, 320) for address in reply_to[:10]],
            "return_path": _clip(return_path, 320),
            "sender": _clip(sender, 320),
            "subject": _clip(subject, 300),
            "date": _clip(_decode_header_value(_first(items, "date")), 120),
            "message_id_domain": _domain_of((message_id or "").strip("<>")),
            "received_count": received_count,
            "received_timezone_offsets": sorted(set(received_offsets)),
        },
        "authentication": {
            "summary": summary,
            "results": auth_results,
            "dkim_signatures": _dkim_signatures(items),
            "trusted_authserv_ids_configured": bool(trusted_ids),
            "note": "Parsed from the message as written. Anyone who handled the message can add or forge these "
                    "lines, and PhishGuard has not independently verified them.",
        },
        "message": {
            "has_plain_text": body["has_plain_text"],
            "has_html": body["has_html"],
            "html_share_of_text": round(body["html_chars"] / total_chars, 3) if total_chars else None,
            "urgency_phrases": phrases[:10],
            "attachments": attachments[:20],
            "attachment_count": len(attachments),
            "remote_images_not_loaded": body["remote_images"],
        },
        "indicators": indicators + information,
        "url_model": url_model,
        "links": {
            "found": len(collected.links) + collected.over_limit,
            "analysed": len(analysed) if url_model["available"] else 0,
            "limit": limits.max_links_analysed,
            "results": analysed,
            "skipped": [{"reason": reason, "count": count} for reason, count in sorted(collected.skipped.items())],
        },
        "unavailable": unavailable,
        "parse_defects": sorted(set(defects)),
    }
