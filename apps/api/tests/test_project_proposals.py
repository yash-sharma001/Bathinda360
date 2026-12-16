"""Ward project proposals: councillor proposes → Mayor approves with a fund sanction (or returns/rejects) →
councillor and department report progress and spending → extra funds need the Mayor again."""

from datetime import date, timedelta

from sqlalchemy import select

from app.models import Department, Notification

API = "/api/v1"


def _proposal(db, **over):
    roads = db.scalar(select(Department).where(Department.code == "ROADS"))
    start = date.today() + timedelta(days=10)
    body = {
        "name": "Tile paving of inner lanes", "description": "Interlocking tiles on three inner lanes of the ward.",
        "justification": "Lanes flood and become mud tracks every monsoon.", "department_id": str(roads.id),
        "estimated_cost": 1_500_000, "start_date": str(start), "planned_end_date": str(start + timedelta(days=90)),
        "milestones": [{"title": "Estimate approved", "planned_date": str(start + timedelta(days=10))},
                       {"title": "Lanes completed", "planned_date": str(start + timedelta(days=90))}],
    }
    body.update(over)
    return body


def _propose(client, auth, db, who="councillor6", **over):
    r = client.post(f"{API}/projects/proposals", headers=auth(who), json=_proposal(db, **over))
    assert r.status_code == 201, r.text
    return r.json()


def test_councillor_proposes_and_mayor_approves_with_sanction(client, auth, db, users):
    p = _propose(client, auth, db)
    assert p["approval_status"] == "PROPOSED" and p["ward"]["number"] == 6 and p["code"].startswith("W06-P")
    assert len(p["milestones"]) == 2 and p["fund_requests"][0]["status"] == "PENDING"
    # Mayor was notified; the proposal is not in the approved register yet.
    assert db.scalar(select(Notification).where(Notification.user_id == users["mayor"].id, Notification.title.like("New project proposal%")))
    assert all(i["id"] != p["id"] for i in client.get(f"{API}/projects", headers=auth("mayor")).json()["items"])
    inbox = client.get(f"{API}/project-approvals", headers=auth("mayor")).json()
    assert inbox["counts"]["proposals_awaiting"] == 1

    # Councillor cannot report on it before approval.
    assert client.post(f"{API}/projects/{p['id']}/updates", headers=auth("councillor6"), json={"progress_percent": 10, "note": "Started early"}).status_code == 404

    r = client.post(f"{API}/projects/{p['id']}/decision", headers=auth("mayor"), json={"decision": "APPROVE", "sanctioned_amount": 1_400_000, "note": "OK"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["approval_status"] == "APPROVED" and d["sanctioned_budget"] == 1_400_000
    assert d["approval"]["decided_by"]["full_name"] == "Mayor"
    assert any(i["id"] == p["id"] for i in client.get(f"{API}/projects", headers=auth("mayor")).json()["items"])
    assert db.scalar(select(Notification).where(Notification.user_id == users["councillor6"].id, Notification.title.like("Approved:%")))
    assert db.scalar(select(Notification).where(Notification.user_id == users["head_roads"].id, Notification.title.like("Approved:%")))


def test_councillor_reports_progress_spending_and_milestones(client, auth, db):
    p = _propose(client, auth, db)
    client.post(f"{API}/projects/{p['id']}/decision", headers=auth("mayor"), json={"decision": "APPROVE", "sanctioned_amount": 1_000_000})
    pid = p["id"]
    r = client.post(f"{API}/projects/{pid}/updates", headers=auth("councillor6"), json={"progress_percent": 30, "note": "Two lanes done"})
    assert r.status_code == 201 and r.json()["progress_percent"] == 30 and r.json()["status"] == "IN_PROGRESS"
    r = client.post(f"{API}/projects/{pid}/expenditures", headers=auth("councillor6"),
                    json={"amount": 400_000, "spent_on": str(date.today()), "description": "Running bill 1"})
    assert r.status_code == 201
    assert r.json()["expenditures"][0]["recorded_by"]["role"].startswith("Ward Councillor")
    ms = r.json()["milestones"][0]["id"]
    assert client.patch(f"{API}/projects/{pid}/milestones/{ms}", headers=auth("councillor6"), json={"actual_date": str(date.today())}).status_code == 200
    # Spending above the sanction is refused until more funds are approved.
    r = client.post(f"{API}/projects/{pid}/expenditures", headers=auth("councillor6"),
                    json={"amount": 700_000, "spent_on": str(date.today()), "description": "Running bill 2"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "exceeds_sanction"
    # Mayor sees progress (read-only) but cannot report.
    m = client.get(f"{API}/projects/{pid}", headers=auth("mayor")).json()
    assert m["progress_percent"] == 30 and m["spent"] == 400_000 and m["can_report"] is False
    assert client.post(f"{API}/projects/{pid}/updates", headers=auth("mayor"), json={"progress_percent": 50, "note": "x" * 6}).status_code == 404
    # Another ward's councillor cannot see or report on it.
    assert client.get(f"{API}/projects/{pid}", headers=auth("councillor7")).status_code == 404
    assert client.post(f"{API}/projects/{pid}/updates", headers=auth("councillor7"), json={"progress_percent": 50, "note": "x" * 6}).status_code == 404


def test_additional_funds_need_mayor(client, auth, db):
    p = _propose(client, auth, db)
    pid = p["id"]
    client.post(f"{API}/projects/{pid}/decision", headers=auth("mayor"), json={"decision": "APPROVE", "sanctioned_amount": 1_000_000})
    r = client.post(f"{API}/projects/{pid}/fund-requests", headers=auth("councillor6"), json={"amount": 300_000, "purpose": "Extra lane added after survey"})
    assert r.status_code == 201
    assert client.post(f"{API}/projects/{pid}/fund-requests", headers=auth("councillor6"), json={"amount": 1000, "purpose": "Another request now"}).status_code == 409
    fr = next(f for f in r.json()["fund_requests"] if f["kind"] == "ADDITIONAL")
    assert client.get(f"{API}/project-approvals", headers=auth("mayor")).json()["counts"]["fund_requests"] == 1
    # Councillor, commissioner and admin cannot sanction funds.
    for who in ("councillor6", "commissioner", "admin"):
        assert client.post(f"{API}/projects/{pid}/fund-requests/{fr['id']}/decision", headers=auth(who),
                           json={"approve": True, "approved_amount": 300_000}).status_code == 403
    r = client.post(f"{API}/projects/{pid}/fund-requests/{fr['id']}/decision", headers=auth("mayor"), json={"approve": True, "approved_amount": 250_000})
    assert r.status_code == 200 and r.json()["sanctioned_budget"] == 1_250_000


def test_return_resubmit_and_reject(client, auth, db):
    p = _propose(client, auth, db)
    pid = p["id"]
    assert client.post(f"{API}/projects/{pid}/decision", headers=auth("mayor"), json={"decision": "RETURN"}).status_code == 422  # reason required
    r = client.post(f"{API}/projects/{pid}/decision", headers=auth("mayor"), json={"decision": "RETURN", "note": "Attach the engineer's estimate"})
    assert r.json()["approval_status"] == "RETURNED"
    assert client.get(f"{API}/projects/{pid}", headers=auth("councillor6")).json()["can_resubmit"] is True
    # Only the proposer may revise.
    assert client.put(f"{API}/projects/{pid}/proposal", headers=auth("councillor7"), json=_proposal(db)).status_code == 404
    r = client.put(f"{API}/projects/{pid}/proposal", headers=auth("councillor6"), json=_proposal(db, estimated_cost=1_200_000))
    assert r.status_code == 200 and r.json()["approval_status"] == "PROPOSED" and r.json()["estimated_cost"] == 1_200_000
    r = client.post(f"{API}/projects/{pid}/decision", headers=auth("mayor"), json={"decision": "REJECT", "note": "Not a priority this year"})
    assert r.json()["approval_status"] == "REJECTED"
    assert client.post(f"{API}/projects/{pid}/decision", headers=auth("mayor"), json={"decision": "APPROVE", "sanctioned_amount": 5}).status_code == 409


def test_proposal_permissions_and_validation(client, auth, db):
    for who in ("mayor", "head_roads", "citizen", "commissioner", "admin"):
        assert client.post(f"{API}/projects/proposals", headers=auth(who), json=_proposal(db)).status_code == 403
    bad = _proposal(db, milestones=[{"title": "Way too late", "planned_date": str(date.today() + timedelta(days=400))}])
    assert client.post(f"{API}/projects/proposals", headers=auth("councillor6"), json=bad).status_code == 422
    p = _propose(client, auth, db)
    for who in ("commissioner", "councillor6", "head_roads", "admin"):
        assert client.post(f"{API}/projects/{p['id']}/decision", headers=auth(who),
                           json={"decision": "APPROVE", "sanctioned_amount": 100}).status_code == 403
    # Proposals never appear on the public transparency portal.
    pub = client.get(f"{API}/public/projects").json()
    assert all(i.get("code") != p["code"] for i in (pub.get("items") if isinstance(pub, dict) else pub))
