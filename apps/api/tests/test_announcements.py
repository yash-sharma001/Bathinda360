"""Info Center updates: who may publish, who is notified, preferences, withdrawal and the public feed."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import Announcement, CitizenProfile, Notification, Ward

API = "/api/v1"


def _post(client, headers, **kw):
    body = {"title": "Water supply interruption", "body": "Water will be off from 10:00 to 16:00 for repairs.",
            "category": "WATER", "severity": "INFO"} | kw
    return client.post(f"{API}/announcements", headers=headers, json=body)


def _inbox(db, user, **filters):
    q = select(Notification).where(Notification.user_id == user.id, Notification.entity_type == "announcement")
    for k, v in filters.items():
        q = q.where(getattr(Notification, k) == v)
    return db.scalars(q).all()


def _move_to_ward(db, user, number):
    w = db.scalar(select(Ward).where(Ward.number == number))
    db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id)).ward_id = w.id
    db.commit()
    return w


def test_citywide_update_reaches_citizens_and_is_public(client, auth, users, db):
    r = _post(client, auth("mayor"), title="City-wide drain cleaning", category="WEATHER_SAFETY")
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["issuer"] == "Office of the Mayor" and a["ward"] is None and a["recipients_count"] == 2
    assert len(_inbox(db, users["citizen"], channel="IN_APP")) == 1
    assert len(_inbox(db, users["citizen2"], channel="IN_APP")) == 1
    # The citizen opted into SMS, but no SMS provider is connected: recorded as not sent, never as sent.
    sms = _inbox(db, users["citizen"], channel="SMS")
    assert [n.status for n in sms] == ["NOT_SENT_ADAPTER_DISABLED"]
    pub = client.get(f"{API}/public/announcements").json()
    assert [i["title"] for i in pub["items"]] == ["City-wide drain cleaning"]
    assert "author_id" not in pub["items"][0] and "recipients_count" not in pub["items"][0]


def test_councillor_publishes_to_own_ward_only(client, auth, users, db):
    _move_to_ward(db, users["citizen2"], 7)
    r = _post(client, auth("councillor6"), category="EVENT", title="Ward meeting on Saturday")
    assert r.status_code == 201, r.text
    assert r.json()["ward"]["number"] == 6 and r.json()["issuer"] == "Councillor, Ward 06"
    assert len(_inbox(db, users["citizen"], channel="IN_APP")) == 1  # lives in ward 6
    assert len(_inbox(db, users["citizen2"])) == 0         # lives in ward 7
    assert len(_inbox(db, users["councillor6"])) == 0      # the author is not notified of their own update
    ward7 = db.scalar(select(Ward).where(Ward.number == 7))
    r = _post(client, auth("councillor6"), ward_id=str(ward7.id))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "ward_scope"


def test_ward_update_informs_that_wards_councillor(client, auth, users, db):
    ward6 = db.scalar(select(Ward).where(Ward.number == 6))
    assert _post(client, auth("head_light"), category="POWER_STREETLIGHT", ward_id=str(ward6.id)).status_code == 201
    assert len(_inbox(db, users["councillor6"])) == 1
    assert len(_inbox(db, users["councillor7"])) == 0


def test_roles_without_permission_cannot_publish(client, auth, users):
    for who in ("citizen", "auditor", "fo_light"):
        assert _post(client, auth(who)).status_code == 403, who


def test_preferences_mute_topics_but_not_urgent_alerts(client, auth, users, db):
    r = client.put(f"{API}/notifications/preferences", headers=auth("citizen"),
                   json={"enabled": True, "topics": ["SANITATION", "EVENT", "NOT_A_TOPIC"]})
    assert r.status_code == 200
    assert r.json()["city_updates"]["topics"] == ["SANITATION", "EVENT"]
    _post(client, auth("commissioner"), category="WATER", severity="INFO")
    assert len(_inbox(db, users["citizen"], channel="IN_APP")) == 0
    assert len(_inbox(db, users["citizen2"], channel="IN_APP")) == 1
    _post(client, auth("commissioner"), category="WATER", severity="URGENT", title="Contaminated supply: boil water")
    assert len(_inbox(db, users["citizen"], channel="IN_APP")) == 1
    # Staff accounts have no citizen preferences.
    assert client.get(f"{API}/notifications/preferences", headers=auth("mayor")).status_code == 403


def test_withdraw_rules_and_public_visibility(client, auth, users, db):
    a = _post(client, auth("mayor")).json()
    assert client.post(f"{API}/announcements/{a['id']}/withdraw", headers=auth("head_light")).status_code == 403
    r = client.post(f"{API}/announcements/{a['id']}/withdraw", headers=auth("commissioner"))
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN"
    assert client.get(f"{API}/public/announcements").json()["total"] == 0
    detail = client.get(f"{API}/public/announcements/{a['id']}").json()
    assert detail["status"] == "WITHDRAWN" and "withdrawn" in detail["body"]


def test_expired_updates_move_to_archive(client, auth, users, db):
    a = _post(client, auth("commissioner"), valid_until=(datetime.now(UTC) + timedelta(hours=1)).isoformat()).json()
    db.get(Announcement, a["id"]).valid_until = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert client.get(f"{API}/public/announcements").json()["total"] == 0
    archive = client.get(f"{API}/public/announcements", params={"archive": "true"}).json()
    assert archive["total"] == 1 and archive["items"][0]["active"] is False
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert _post(client, auth("commissioner"), valid_until=past).status_code == 422
    assert _post(client, auth("commissioner"), link_url="http://insecure.example").status_code == 422


def test_ward_filter_and_notification_kinds(client, auth, users, db):
    ward6 = db.scalar(select(Ward).where(Ward.number == 6))
    ward7 = db.scalar(select(Ward).where(Ward.number == 7))
    _post(client, auth("commissioner"), title="City notice")
    _post(client, auth("commissioner"), title="Ward 7 notice", ward_id=str(ward7.id))
    titles = {i["title"] for i in client.get(f"{API}/public/announcements", params={"ward_id": str(ward6.id)}).json()["items"]}
    assert titles == {"City notice"}
    r = client.get(f"{API}/notifications", headers=auth("citizen"), params={"kind": "updates", "channel": "IN_APP"}).json()
    assert [n["entity_type"] for n in r["items"]] == ["announcement"] and r["unread_updates"] == 1
    assert client.get(f"{API}/notifications", headers=auth("citizen"), params={"kind": "activity"}).json()["total"] == 0
