from __future__ import annotations

import pytest

from app.models import Offer, OfferRevision
from app.schemas.offer import TrainingIncrementPolicy
from app.services import documents, offers

from tests.helpers import create_candidate, create_offer, move_to_issued, offer_data, patch, post


def training_policy(**overrides) -> dict:
    payload = {
        "enabled": True,
        "training_period_months": 1,
        "training_monthly_salary_inr": 14000,
        "food_provided": True,
        "site_accommodation_free": True,
        "post_training_salary_min_inr": 18000,
        "post_training_salary_max_inr": 25000,
        "post_training_duration_months": 6,
        "first_increment_after_months": 6,
        "first_increment_max_percent": 30,
        "increment_criteria": "individual performance, work quality, discipline, behaviour and overall commitment",
    }
    payload.update(overrides)
    return payload


def test_default_policy_is_seeded(admin_client, db_session):
    company = admin_client.get("/api/v1/company").json()
    policy = company["default_training_policy"]
    assert policy is not None
    assert policy["training_period_months"] == 1
    assert policy["training_monthly_salary_inr"] == 14000
    assert policy["food_provided"] is True
    assert policy["site_accommodation_free"] is True
    assert policy["post_training_salary_min_inr"] == 18000
    assert policy["post_training_salary_max_inr"] == 25000
    assert policy["post_training_duration_months"] == 6
    assert policy["first_increment_after_months"] == 6
    assert policy["first_increment_max_percent"] == 30
    assert policy["increment_criteria"] == "individual performance, work quality, discipline, behaviour and overall commitment"


def test_hr_can_update_policy_defaults(hr_client):
    response = patch(
        hr_client,
        "/api/v1/company/training-policy",
        json=training_policy(training_monthly_salary_inr=15000, post_training_salary_max_inr=28000),
    )
    assert response.status_code == 200, response.text
    policy = response.json()["default_training_policy"]
    assert policy["training_monthly_salary_inr"] == 15000
    assert policy["post_training_salary_max_inr"] == 28000


def test_policy_rejects_min_gt_max(admin_client):
    response = patch(
        admin_client,
        "/api/v1/company/training-policy",
        json=training_policy(post_training_salary_min_inr=30000, post_training_salary_max_inr=25000),
    )
    assert response.status_code == 422
    assert "minimum" in response.text.lower() or "exceed" in response.text.lower()


def test_policy_rejects_invalid_increment():
    with pytest.raises(Exception):
        TrainingIncrementPolicy.model_validate(training_policy(first_increment_max_percent=150))


def test_snapshot_freezes_policy(admin_client, hr_client, hiring_client, db_session):
    candidate = create_candidate(admin_client)
    data = offer_data()
    data["training_policy"] = training_policy()
    offer = create_offer(
        admin_client,
        candidate["id"],
        data=data,
    )
    offer_id = offer["id"]

    # Issue the offer (creates an OfferRevision snapshot).
    _, token = move_to_issued(hr_client, hiring_client, offer_id)

    # The revision's frozen snapshot must contain the policy.
    offer_row = db_session.get(Offer, offer_id)
    current_revision = offer_row.current_revision
    assert current_revision is not None
    assert "training_policy" in current_revision.snapshot
    assert current_revision.snapshot["training_policy"]["training_monthly_salary_inr"] == 14000
    assert current_revision.snapshot["training_policy"]["post_training_salary_max_inr"] == 25000

    # Mutating company defaults afterwards must not change the issued snapshot.
    patch(
        hr_client,
        "/api/v1/company/training-policy",
        json=training_policy(training_monthly_salary_inr=99999),
    )
    db_session.expire_all()
    offer_row = db_session.get(Offer, offer_id)
    frozen = offer_row.current_revision.snapshot["training_policy"]
    assert frozen["training_monthly_salary_inr"] == 14000


def test_rendered_html_contains_policy_terms():
    policy = training_policy()
    html = documents.render_training_policy_block(policy)
    assert "1. First Month – Training Period" in html
    assert "₹14,000 per month" in html
    assert "Food and accommodation within the salary." in html
    assert "However, free accommodation will be provided to employees who choose to stay at the work site." in html
    assert "2. Salary After Training (2nd to 7th Month)" in html
    assert "₹18,000 – ₹25,000 per month" in html
    assert "After successful completion of the first month's training" in html or "After successful completion of the first month&#x27;s training" in html or "first month" in html
    assert "This salary structure will continue for the next six months." in html
    assert "3. First Salary Increment (After 6 Months)" in html
    assert "Up to 30% increment" in html
    assert "The first salary increment will be considered after completion of six months." in html
    assert "Employees may receive an increment of up to 30%." in html
    assert "individual performance, work quality, discipline, behaviour and overall commitment" in html

    no_food_html = documents.render_training_policy_block(training_policy(food_provided=False))
    assert "No food provided." in no_food_html
    assert "Free accommodation will be provided to employees who choose to stay at the work site." in no_food_html


def test_rendered_pdf_contains_policy_terms():
    policy = training_policy()
    html = documents.render_training_policy_block(policy)
    full = f"<html><body><h1>Offer</h1>{html}</body></html>"
    pdf = documents.render_pdf(full)
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 2000


def test_disabled_policy_renders_nothing():
    assert documents.render_training_policy_block(training_policy(enabled=False)) == ""
    assert documents.render_training_policy_block(training_policy(enabled=False, include_training_policy=False)) == ""


def test_render_offer_document_without_training_policy(db_session):
    from app.services.offers import get_company, resolve_template
    company = get_company(db_session)
    template = resolve_template(db_session, None)

    snapshot = {
        "schema_version": 1,
        "offer": {
            "number": "MEW-OL-TEST-001",
            "official_number": "MREW/OL/2026/000001",
            "date": "2026-11-25",
            "expires_at": "2026-12-09",
            "revision_number": 1,
        },
        "company": {
            "name": "MR. ELECTRICAL WORKS",
            "legal_name": "MR. ELECTRICAL WORKS",
            "tagline": company.tagline,
            "website": company.website,
            "email": company.email,
            "phone": company.phone,
            "address_line1": company.address_line1,
            "city": company.city,
            "state": company.state,
            "postal_code": company.postal_code,
            "country": company.country,
            "primary_color": company.primary_color,
        },
        "candidate": {
            "candidate_code": "CAND-01",
            "full_name": "Rajesh Kumar",
            "email": "rajesh@example.com",
            "phone": "+91 98765 43210",
        },
        "employment": {
            "job_title": "Site Electrical Engineer",
            "department": "Projects",
            "employment_type": "FULL_TIME",
            "joining_date": "2026-12-01",
            "work_location": "Patancheru Site",
            "reporting_manager": "Project Head",
            "probation_months": 3,
            "working_days": "Monday to Saturday",
            "working_hours": "9:00 AM to 6:00 PM",
        },
        "compensation": {
            "currency": "INR",
            "annual_ctc": 360000,
            "monthly_gross": 30000,
            "payment_frequency": "MONTHLY",
            "earnings": [],
            "deductions": [],
        },
        "terms": {
            "probation": "The first three months are probation.",
            "notice_period": "One month notice required.",
        },
        "include_training_policy": False,
        "compensation_mode": "STANDARD",
        "training_policy": training_policy(enabled=False),
    }

    rendered_html = documents.render_document(template.html_content, snapshot, for_pdf=False)

    # Must have correct company name, without the old typo
    assert "MR. ELECTRICAL WORKS" in rendered_html
    assert "MR ELECTRIC WORKS" not in rendered_html

    # Normal salary formatting and grammar
    assert "₹30,000" in rendered_html
    assert "₹3,60,000" in rendered_html
    assert "Salary is paid monthly on the 4th of every month." in rendered_html

    # Must NOT have any training stipend or site facilities progression
    assert "₹14,000" not in rendered_html
    assert "First Month – Training Period" not in rendered_html
    assert "Food and accommodation within the salary" not in rendered_html
    assert "No food provided" not in rendered_html
    assert "free accommodation will be provided to employees" not in rendered_html
    assert "Up to 30% increment" not in rendered_html
    assert "Salary Structure &amp; Increment Policy for Freshers" not in rendered_html

    # Normal probation term is present
    assert "The first three months are probation." in rendered_html


def test_render_offer_document_with_training_policy(db_session):
    from app.services.offers import get_company, resolve_template
    company = get_company(db_session)
    template = resolve_template(db_session, None)

    snapshot = {
        "schema_version": 1,
        "offer": {
            "number": "MEW-OL-TEST-002",
            "official_number": "MREW/OL/2026/000002",
            "date": "2026-11-25",
            "expires_at": "2026-12-09",
            "revision_number": 1,
        },
        "company": {
            "name": "MR. ELECTRICAL WORKS",
            "legal_name": "MR. ELECTRICAL WORKS",
            "tagline": company.tagline,
            "website": company.website,
            "email": company.email,
            "phone": company.phone,
            "address_line1": company.address_line1,
            "city": company.city,
            "state": company.state,
            "postal_code": company.postal_code,
            "country": company.country,
            "primary_color": company.primary_color,
        },
        "candidate": {
            "candidate_code": "CAND-02",
            "full_name": "Anil Sharma",
            "email": "anil@example.com",
            "phone": "+91 98765 43211",
        },
        "employment": {
            "job_title": "Site Technician",
            "department": "Operations",
            "employment_type": "FULL_TIME",
            "joining_date": "2026-12-01",
            "work_location": "Patancheru Site",
            "reporting_manager": "Site Supervisor",
            "probation_months": 3,
            "working_days": "Monday to Saturday",
            "working_hours": "9:00 AM to 6:00 PM",
        },
        "compensation": {
            "currency": "INR",
            "annual_ctc": 168000,
            "monthly_gross": 14000,
            "payment_frequency": "MONTHLY",
            "earnings": [],
            "deductions": [],
        },
        "terms": {
            "probation": "Standard probation text to be replaced.",
            "notice_period": "One month notice required.",
        },
        "include_training_policy": True,
        "compensation_mode": "TRAINING_PROGRESSION",
        "training_policy": training_policy(enabled=True),
    }

    rendered_html = documents.render_document(template.html_content, snapshot, for_pdf=False)

    # Company name correct
    assert "MR. ELECTRICAL WORKS" in rendered_html
    assert "MR ELECTRIC WORKS" not in rendered_html

    # Employment details table shows Training period and Site facilities
    assert "Training period" in rendered_html
    assert "1 month" in rendered_html
    assert "Site facilities" in rendered_html
    assert "Food &amp; accommodation within salary · Free accommodation at work site" in rendered_html

    # Salary Structure & Increment Policy table is present with all 3 stages
    assert "Salary Structure &amp; Increment Policy for Freshers" in rendered_html
    assert "1. First Month – Training Period" in rendered_html
    assert "₹14,000 per month" in rendered_html
    assert "Food and accommodation within the salary." in rendered_html
    assert "However, free accommodation will be provided to employees who choose to stay at the work site." in rendered_html
    assert "2. Salary After Training (2nd to 7th Month)" in rendered_html
    assert "₹18,000 – ₹25,000 per month" in rendered_html
    assert "This salary structure will continue for the next six months." in rendered_html
    assert "3. First Salary Increment (After 6 Months)" in rendered_html
    assert "Up to 30% increment" in rendered_html
    assert "individual performance, work quality, discipline, behaviour and overall commitment" in rendered_html

    # Dedicated terms clause replaces generic probation
    assert "Training Period, Accommodation &amp; Increment Policy" in rendered_html
    assert "Standard probation text to be replaced" not in rendered_html

    # Draft preview notice on verification box
    assert "Draft preview — QR activates on issue" in rendered_html

    # PDF renders properly
    pdf = documents.render_pdf(documents.render_document(template.html_content, snapshot, for_pdf=True))
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 5000


def test_generator_and_public_portal_respect_training_policy_toggle(admin_client, client):
    # 1. With training policy disabled -> preview & issued portal reflect STANDARD mode
    standard_res = post(
        admin_client,
        "/api/v1/generator/offers",
        json={
            "full_name": "Standard Candidate",
            "job_title": "Electrical Foreman",
            "joining_date": "2026-12-10",
            "monthly_salary": 32000,
            "training_policy": training_policy(enabled=False),
            "issue_immediately": True,
        },
    )
    assert standard_res.status_code == 201, standard_res.text
    std_offer_id = standard_res.json()["offer"]["id"]
    std_token = standard_res.json()["secure_link"].rstrip("/").split("/")[-1]
    std_portal = client.get(f"/api/v1/public/offers/{std_token}")
    assert std_portal.status_code == 200
    assert std_portal.json()["include_training_policy"] is False
    assert std_portal.json()["compensation_mode"] == "STANDARD"
    std_preview = client.get(f"/api/v1/public/offers/{std_token}/preview").text
    assert "Salary Structure &amp; Increment Policy for Freshers" not in std_preview
    assert "₹32,000" in std_preview
    assert admin_client.get(f"/api/v1/offers/{std_offer_id}/pdf").content[:4] == b"%PDF"

    # 2. With training policy enabled -> preview & issued portal reflect TRAINING_PROGRESSION mode
    fresher_res = post(
        admin_client,
        "/api/v1/generator/offers",
        json={
            "full_name": "Fresher Trainee",
            "job_title": "Junior Electrician",
            "joining_date": "2026-12-15",
            "training_policy": training_policy(enabled=True),
            "issue_immediately": True,
        },
    )
    assert fresher_res.status_code == 201, fresher_res.text
    fr_offer_id = fresher_res.json()["offer"]["id"]
    fr_token = fresher_res.json()["secure_link"].rstrip("/").split("/")[-1]
    fr_portal = client.get(f"/api/v1/public/offers/{fr_token}")
    assert fr_portal.status_code == 200
    assert fr_portal.json()["include_training_policy"] is True
    assert fr_portal.json()["compensation_mode"] == "TRAINING_PROGRESSION"
    fr_preview = client.get(f"/api/v1/public/offers/{fr_token}/preview").text
    assert "Salary Structure &amp; Increment Policy for Freshers" in fr_preview
    assert "₹14,000 per month" in fr_preview
    assert "Food and accommodation within the salary." in fr_preview
    assert "₹18,000 – ₹25,000 per month" in fr_preview
    assert "Up to 30% increment" in fr_preview
    assert admin_client.get(f"/api/v1/offers/{fr_offer_id}/pdf").content[:4] == b"%PDF"
