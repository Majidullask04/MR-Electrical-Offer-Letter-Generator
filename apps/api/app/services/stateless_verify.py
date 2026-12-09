"""Stateless, tamper-proof offer verification using HMAC-SHA256.

The QR code / PDF verification link embeds a compact signed payload that can be
authenticated on ANY device WITHOUT a database lookup. The signature proves the
payload was minted by the trusted server (secret key holder); changing any field
invalidates the signature.

Token format
    <base64url(payload_canonical_json)>.<base64url(hmac_sha256(secret, payload)>

The payload uses short keys to keep QR density low:
    v, id, ref, name, role, dept, type, join, issue, valid, loc, mgr,
    stipend, postRange
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import date, datetime
from typing import Any

from app.config import settings

SIGNING_VERSION = 1

# Compact field names that map onto the richer offer snapshot.
_FIELD_KEYS = (
    "v",       # version
    "id",      # official offer number (MREW/OL/2026/000003)
    "ref",     # draft reference (MEW-OL-2026-0019)
    "name",    # candidate full name
    "role",    # job title
    "dept",    # department
    "type",    # employment type label
    "join",    # joining date (ISO)
    "issue",   # issue date (ISO)
    "valid",   # validity expiry date (ISO)
    "loc",     # work location
    "mgr",     # reporting manager
    "stipend", # monthly stipend (string INR)
    "postRange",  # post-training salary range, e.g. "18000-25000"
)

_B64_SLICE = {"+": "-", "/": "_", "=": ""}


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(text: str) -> bytes | None:
    padded = text + "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception:  # noqa: BLE001
        return None


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _signature(raw: bytes, *, secret: str) -> bytes:
    return hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).digest()


def sign_payload(payload: dict[str, Any], *, secret: str | None = None) -> str:
    """Return a compact signed token for the given payload."""
    raw = _canonical_bytes(payload)
    key = secret if secret is not None else settings.offer_signing_secret
    return f"{_b64url_encode(raw)}.{_b64url_encode(_signature(raw, secret=key))}"


def verify_token(token: str, *, secret: str | None = None) -> dict[str, Any] | None:
    """Validate a signed token; return the payload when the signature is valid."""
    if not token or "." not in token:
        return None
    part_enc, sig_enc = token.split(".", 1)
    if not part_enc or not sig_enc:
        return None
    payload_bytes = _b64url_decode(part_enc)
    sig_bytes = _b64url_decode(sig_enc)
    if payload_bytes is None or sig_bytes is None:
        return None
    key = secret if secret is not None else settings.offer_signing_secret
    expected = _signature(payload_bytes, secret=key)
    if not hmac.compare_digest(sig_bytes, expected):
        return None
    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("v") != SIGNING_VERSION:
        return None
    return payload


def _iso_date(value: date | datetime | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _employment_type_label(employment: dict[str, Any]) -> str:
    labels = {
        "FULL_TIME": "Full-time",
        "PART_TIME": "Part-time",
        "CONTRACT": "Contract",
        "TEMPORARY": "Temporary",
        "INTERNSHIP": "Internship",
    }
    return labels.get(str(employment.get("employment_type") or ""), str(employment.get("employment_type") or ""))


def _stipend_string(compensation: dict[str, Any]) -> str:
    stipend = compensation.get("stipend")
    if stipend is None:
        return ""
    try:
        return str(int(float(stipend)))
    except (TypeError, ValueError):
        return str(stipend)


def _post_range_string(compensation: dict[str, Any], training_policy: dict[str, Any] | None) -> str:
    policy = training_policy or {}
    if "enabled" in policy and not (
        policy.get("enabled")
        or policy.get("include_training_policy")
        or policy.get("compensation_mode") == "TRAINING_PROGRESSION"
    ):
        return ""
    lo = policy.get("post_training_salary_min_inr")
    hi = policy.get("post_training_salary_max_inr")
    if lo is None or hi is None:
        return ""
    try:
        return f"{int(float(lo))}-{int(float(hi))}"
    except (TypeError, ValueError):
        return ""


def build_signed_token_from_snapshot(snapshot: dict[str, Any]) -> str:
    """Build a signed verification token from a rendered offer snapshot."""
    offer = snapshot.get("offer") or {}
    candidate = snapshot.get("candidate") or {}
    employment = snapshot.get("employment") or {}
    compensation = snapshot.get("compensation") or {}
    policy = snapshot.get("training_policy")

    payload = {
        "v": SIGNING_VERSION,
        "id": (offer.get("official_number") or offer.get("number") or "").strip(),
        "ref": (offer.get("number") or "").strip(),
        "name": (candidate.get("full_name") or "").strip(),
        "role": (employment.get("job_title") or "").strip(),
        "dept": (employment.get("department") or "").strip(),
        "type": _employment_type_label(employment),
        "join": _iso_date(employment.get("joining_date")),
        "issue": _iso_date(offer.get("date")),
        "valid": _iso_date(offer.get("expires_at")),
        "loc": (employment.get("work_location") or "").strip(),
        "mgr": (employment.get("reporting_manager") or "").strip(),
        "stipend": _stipend_string(compensation),
        "postRange": _post_range_string(compensation, policy),
    }
    # Drop empty optional fields to keep the QR small.
    for key in list(payload):
        if payload[key] in ("", None):
            del payload[key]
    return sign_payload(payload)


def get_public_verify_base_url() -> str:
    """Resolve the public verification base URL, stripping any trailing slash.

    Prioritizes ``PUBLIC_VERIFY_BASE_URL`` (then ``NEXT_PUBLIC_VERIFY_BASE_URL``)
    from the environment before falling back to ``settings.public_verify_base_url``
    so generated PDFs and QR codes never fall back to localhost.
    """
    env_url = (
        os.getenv("PUBLIC_VERIFY_BASE_URL")
        or os.getenv("NEXT_PUBLIC_VERIFY_BASE_URL")
        or ""
    ).strip()
    if env_url:
        return env_url.rstrip("/")
    configured = (settings.public_verify_base_url or "").strip().rstrip("/")
    return configured or "https://www.mrelectricalworks.in"


def verification_url(raw_token: str) -> str:
    """Public verification URL using the configured public base origin."""
    base = get_public_verify_base_url()
    return f"{base}/verify/{raw_token.lstrip('/')}"


def build_signed_token_from_offer(
    offer,
    *,
    official_number: str | None = None,
    issued_at: date | datetime | None = None,
    expires_at: date | datetime | None = None,
) -> str:
    """Build a signed verification token directly from an Offer/Candidate row.

    Avoids depending on the full render snapshot (which itself needs the token),
    so issuance and snapshot building stay decoupled. The same field names are
    used as in ``build_signed_token_from_snapshot`` for consistency.
    """
    data = offer.data or {}
    employment = data.get("employment") or {}
    compensation = data.get("compensation") or {}
    policy = data.get("training_policy") or (offer.training_policy or {})
    candidate = offer.candidate

    payload = {
        "v": SIGNING_VERSION,
        "id": (official_number or offer.official_offer_number or offer.offer_number or "").strip(),
        "ref": (offer.offer_number or "").strip(),
        "name": (candidate.full_name if candidate else "").strip(),
        "role": (employment.get("job_title") or "").strip(),
        "dept": (employment.get("department") or "").strip(),
        "type": _employment_type_label(employment),
        "join": _iso_date(employment.get("joining_date")),
        "issue": _iso_date(issued_at or offer.issued_at),
        "valid": _iso_date(expires_at or offer.expires_at),
        "loc": (employment.get("work_location") or "").strip(),
        "mgr": (employment.get("reporting_manager") or "").strip(),
        "stipend": _stipend_string(compensation),
        "postRange": _post_range_string(compensation, policy),
    }
    for key in list(payload):
        if payload[key] in ("", None):
            del payload[key]
    return sign_payload(payload)
