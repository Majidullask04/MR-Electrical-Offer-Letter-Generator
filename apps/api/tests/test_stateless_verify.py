"""Unit tests for the stateless HMAC-SHA256 offer verification signing."""

import pytest

from app.config import Settings
from app.services import stateless_verify as sv


@pytest.fixture()
def sample_payload() -> dict:
    return {
        "v": 1,
        "id": "MREW/OL/2026/000003",
        "ref": "MEW-OL-2026-0019",
        "name": "Aarav Deshmukh",
        "role": "Electrical Technician",
        "dept": "Projects",
        "type": "Full-time",
        "join": "2026-12-22",
        "issue": "2026-12-07",
        "valid": "2026-12-21",
        "loc": "Patancheru, Hyderabad",
        "mgr": "Nekbor Seikh",
        "stipend": "14000",
        "postRange": "18000-25000",
    }


def test_sign_then_verify_roundtrip(sample_payload):
    token = sv.sign_payload(sample_payload)
    decoded = sv.verify_token(token)
    assert decoded is not None
    assert decoded == sample_payload


def test_token_is_deterministic_and_urlsafe(sample_payload):
    token = sv.sign_payload(sample_payload)
    assert " " not in token
    assert "+" not in token
    assert "/" not in token
    assert "=" not in token
    assert token.count(".") == 1


def test_tampering_is_detected(sample_payload):
    token = sv.sign_payload(sample_payload)
    tampered = token.rsplit(".", 1)[0] + "." + "A" * 16
    assert sv.verify_token(tampered) is None


def test_payload_mutation_invalidates_signature(sample_payload):
    token = sv.sign_payload(sample_payload)
    # Corrupt the payload half without changing the signature half.
    payload_half = token.split(".", 1)[0]
    import base64

    padded = payload_half + "=" * (-len(payload_half) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    mutated = base64.urlsafe_b64encode(raw.replace(b"Aarav", b"Aravz")).decode("ascii").rstrip("=")
    bad_token = f"{mutated}.{token.split('.', 1)[1]}"
    assert sv.verify_token(bad_token) is None


def test_signature_requires_matching_secret(sample_payload):
    token_a = sv.sign_payload(sample_payload, secret="secret-a-aaaaaaaaaaaaaaaaaaaaaaaa")
    token_b = sv.sign_payload(sample_payload, secret="secret-b-bbbbbbbbbbbbbbbbbbbbbb")
    assert token_a != token_b
    assert sv.verify_token(token_a, secret="secret-a-aaaaaaaaaaaaaaaaaaaaaaaa") is not None
    assert sv.verify_token(token_a, secret="secret-b-bbbbbbbbbbbbbbbbbbbbbb") is None


def test_verify_rejects_garbage():
    assert sv.verify_token("") is None
    assert sv.verify_token("not.a.token") is None
    assert sv.verify_token("abc") is None


def test_verify_rejects_wrong_version(sample_payload):
    payload = dict(sample_payload, v=99)
    token = sv.sign_payload(payload)
    assert sv.verify_token(token) is None


def test_public_base_url_used_for_verification_url(monkeypatch):
    monkeypatch.setenv("PUBLIC_VERIFY_BASE_URL", "https://www.mrelectricalworks.in/")
    url = sv.verification_url("abc123")
    assert url == "https://www.mrelectricalworks.in/verify/abc123"
    assert "localhost:3000" not in url

    monkeypatch.delenv("PUBLIC_VERIFY_BASE_URL", raising=False)
    monkeypatch.setenv("NEXT_PUBLIC_VERIFY_BASE_URL", "https://portal.mrelectricalworks.in/")
    assert sv.verification_url("abc123") == "https://portal.mrelectricalworks.in/verify/abc123"

    monkeypatch.delenv("NEXT_PUBLIC_VERIFY_BASE_URL", raising=False)
    s = Settings(public_verify_base_url="https://www.mrelectricalworks.in/")
    monkeypatch.setattr(sv.settings, "public_verify_base_url", s.public_verify_base_url)
    assert sv.verification_url("abc123") == "https://www.mrelectricalworks.in/verify/abc123"


def test_build_token_from_offer_snapshot(sample_payload):
    snapshot = {
        "offer": {
            "official_number": sample_payload["id"],
            "number": sample_payload["ref"],
            "date": "2026-12-07",
            "expires_at": "2026-12-21",
        },
        "candidate": {"full_name": sample_payload["name"]},
        "employment": {
            "job_title": sample_payload["role"],
            "department": sample_payload["dept"],
            "employment_type": "FULL_TIME",
            "joining_date": "2026-12-22",
            "work_location": sample_payload["loc"],
            "reporting_manager": sample_payload["mgr"],
        },
        "compensation": {"stipend": 14000},
        "training_policy": {
            "post_training_salary_min_inr": 18000,
            "post_training_salary_max_inr": 25000,
        },
    }
    token = sv.build_signed_token_from_snapshot(snapshot)
    payload = sv.verify_token(token)
    assert payload is not None
    assert payload["id"] == sample_payload["id"]
    assert payload["name"] == sample_payload["name"]
    assert payload["role"] == sample_payload["role"]
    assert payload["type"] == "Full-time"
    assert payload["stipend"] == "14000"
    assert payload["postRange"] == "18000-25000"


def test_build_token_omits_post_range_when_training_policy_disabled():
    snapshot = {
        "offer": {"official_number": "MREW/OL/2026/000010", "number": "MEW-OL-2026-0010", "date": "2026-12-07"},
        "candidate": {"full_name": "Standard Candidate"},
        "employment": {"job_title": "Site Engineer", "employment_type": "FULL_TIME", "joining_date": "2026-12-22"},
        "compensation": {"monthly_gross": 35000},
        "training_policy": {
            "enabled": False,
            "include_training_policy": False,
            "post_training_salary_min_inr": 18000,
            "post_training_salary_max_inr": 25000,
        },
    }
    token = sv.build_signed_token_from_snapshot(snapshot)
    payload = sv.verify_token(token)
    assert payload is not None
    assert "postRange" not in payload


def test_stateless_endpoint_verifies_without_database_record(client, sample_payload):
    token = sv.sign_payload(sample_payload)
    res = client.get(f"/api/v1/public/verify/stateless/{token}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["verdict"] == "VALID"
    assert body["record"]["offer_id"] == sample_payload["id"]
    assert body["record"]["candidate_name"] == sample_payload["name"]
    assert body["record"]["designation"] == sample_payload["role"]
    assert body["record"]["department"] == sample_payload["dept"]
    assert body["record"]["work_location"] == sample_payload["loc"]
    assert body["record"]["reporting_manager"] == sample_payload["mgr"]
    assert body["record"]["employment_type"] == sample_payload["type"]


def test_stateless_endpoint_rejects_tampered_token(client, sample_payload):
    token = sv.sign_payload(sample_payload)
    tampered = token.rsplit(".", 1)[0] + "." + "A" * 16
    res = client.get(f"/api/v1/public/verify/stateless/{tampered}")
    assert res.status_code == 200
    assert res.json()["verdict"] == "INVALID"
    assert res.json()["record"] is None


def test_stateless_endpoint_marks_expired_token(client, sample_payload):
    expired_payload = dict(sample_payload, valid="2020-01-01")
    token = sv.sign_payload(expired_payload)
    res = client.get(f"/api/v1/public/verify/stateless/{token}")
    assert res.status_code == 200
    body = res.json()
    assert body["verdict"] == "EXPIRED"
    assert body["record"] is not None
    assert body["record"]["offer_id"] == sample_payload["id"]


def test_generated_offer_and_preview_never_use_localhost_verify_url(admin_client, db_session):
    import uuid

    from app.models import Offer
    from tests.helpers import post

    issued = post(
        admin_client,
        "/api/v1/generator/offers",
        json={
            "full_name": "Live Domain Candidate",
            "job_title": "Electrical Technician",
            "joining_date": "2026-12-22",
            "work_location": "Patancheru, Hyderabad",
            "monthly_salary": 24000,
            "issue_immediately": True,
        },
    )
    assert issued.status_code == 201, issued.text
    body = issued.json()
    verif_url = body["verification_url"]
    assert verif_url.startswith("https://www.mrelectricalworks.in/verify/")
    assert "localhost:3000" not in verif_url

    offer_row = db_session.get(Offer, uuid.UUID(body["offer"]["id"]))
    assert offer_row is not None
    revision = offer_row.current_revision
    assert revision is not None
    assert revision.snapshot["verification"]["url"] == verif_url
    assert revision.snapshot["verification"]["qr_data_uri"].startswith("data:image/svg+xml;base64,")
    assert "https://www.mrelectricalworks.in/verify/" in revision.rendered_html
    assert "http://localhost:3000" not in revision.rendered_html

    pdf_resp = admin_client.get(f"/api/v1/offers/{body['offer']['id']}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content[:4] == b"%PDF"
