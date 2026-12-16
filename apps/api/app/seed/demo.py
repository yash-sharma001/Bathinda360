"""Fictional DEMO dataset. Every record has is_demo=True. Names, locations, vehicles, contractors,
budgets and statistics are invented for demonstration and must never be presented as real."""

import random
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal

from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import LineString, Point
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import rules
from app.ai.rules import CategorySpec
from app.core.rbac import R
from app.core.security import hash_password
from app.models import (
    Attachment,
    CitizenProfile,
    CollectionLog,
    Comment,
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    ComplaintStatusHistory,
    Department,
    Feedback,
    InfrastructureAsset,
    InfrastructureIssue,
    MunicipalProject,
    Notification,
    ProjectExpenditure,
    ProjectFundRequest,
    ProjectMilestone,
    ProjectUpdate,
    Role,
    Route,
    SanitationVehicle,
    SanitationWorker,
    User,
    Ward,
    WorkerAttendance,
)
from app.models import ComplaintStatus as S

DOMAIN = "demo.bathinda360.example"

# Development-only credentials (documented in README). Never use in any shared environment.
PASSWORDS = {
    R.SUPER_ADMIN: "Admin@2026!",
    R.MAYOR: "Mayor@2026!",
    R.COMMISSIONER: "Commissioner@2026!",
    R.DEPARTMENT_HEAD: "DeptHead@2026!",
    R.FIELD_OFFICER: "Field@2026!",
    R.CITIZEN: "Citizen@2026!",
    R.AUDITOR: "Auditor@2026!",
    R.COUNCILLOR: "Councillor@2026!",
}

FIRST = ["Gurpreet", "Harjit", "Simran", "Amandeep", "Navjot", "Rajinder", "Manpreet", "Jaspreet", "Kuldeep", "Baljit",
         "Sukhwinder", "Paramjit", "Harpreet", "Ravneet", "Gagandeep", "Anita", "Sunita", "Rakesh", "Vikas", "Neha",
         "Pooja", "Arjun", "Karan", "Meena", "Deepak", "Ishaan", "Tanvi", "Mohit", "Kiran", "Lovepreet"]
LAST = ["Sidhu", "Brar", "Gill", "Dhillon", "Sandhu", "Sharma", "Garg", "Bansal", "Kaur", "Singh", "Mittal", "Goyal",
        "Aggarwal", "Romana", "Bhullar", "Mann", "Jindal", "Grewal", "Kalra", "Arora"]

TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "GARBAGE_NOT_COLLECTED": [
        ("Garbage not collected for 3 days", "Door to door garbage vehicle did not come to our street for three days. Bags are piling up outside houses."),
        ("Tipper not came today", "The garbage tipper has not come today in our gali. Please send the vehicle."),
        ("ਕੂੜਾ ਨਹੀਂ ਚੁੱਕਿਆ ਗਿਆ", "ਸਾਡੀ ਗਲੀ ਵਿੱਚ ਦੋ ਦਿਨਾਂ ਤੋਂ ਕੂੜਾ ਨਹੀਂ ਚੁੱਕਿਆ ਗਿਆ। ਕੂੜੇ ਵਾਲੀ ਗੱਡੀ ਨਹੀਂ ਆਈ।"),
    ],
    "GARBAGE_DUMP": [
        ("Garbage dump near park", "A large heap of garbage has formed near the park entrance. Stray animals are spreading it on the road."),
        ("Overflowing dustbin at market", "The community dustbin near the market is overflowing and smells very bad."),
        ("कूड़े का ढेर सड़क पर", "मुख्य सड़क के किनारे कूड़े का बड़ा ढेर लगा है, बदबू आ रही है।"),
    ],
    "STREET_SWEEPING": [("Street not swept", "Our street has not been swept for a week. Dust and plastic everywhere.")],
    "DEAD_ANIMAL": [("Dead dog on road", "A dead dog is lying on the road near the school gate since morning. Urgent removal needed.")],
    "POTHOLE": [
        ("Big pothole on main road", "There is a deep pothole in the middle of the road. Two-wheelers are falling at night."),
        ("Potholes near school", "Multiple potholes near the school gate fill with water and are dangerous for children."),
        ("ਸੜਕ ਵਿੱਚ ਵੱਡਾ ਟੋਆ", "ਮੁੱਖ ਸੜਕ ਵਿੱਚ ਵੱਡਾ ਟੋਆ ਹੈ, ਰਾਤ ਨੂੰ ਹਾਦਸੇ ਦਾ ਖ਼ਤਰਾ ਹੈ।"),
    ],
    "ROAD_DAMAGE": [("Broken road after pipeline work", "Road was dug for pipeline work and never repaired. The broken road causes dust and traffic jams.")],
    "SEWER_BLOCKAGE": [
        ("Sewer blocked in our street", "The sewer line in our street is blocked and dirty water is coming back into homes."),
        ("Manhole choked", "Manhole is choked and overflowing near the corner house. Bad smell all day."),
        ("ਸੀਵਰ ਬੰਦ ਹੈ", "ਗਲੀ ਦਾ ਸੀਵਰ ਬੰਦ ਹੈ ਅਤੇ ਗੰਦਾ ਪਾਣੀ ਘਰਾਂ ਵਿੱਚ ਆ ਰਿਹਾ ਹੈ।"),
        ("सीवर जाम", "हमारी गली का सीवर जाम है, गंदा पानी घरों के सामने भर गया है।"),
    ],
    "SEWER_OVERFLOW": [("Sewage overflowing on road", "Sewage is overflowing on the road for days. Residents and school children have to walk through it.")],
    "WATER_SUPPLY": [
        ("No water supply since morning", "There has been no water supply in our block since morning. Elderly residents are facing difficulty."),
        ("Low water pressure", "Water pressure is very low for the last week; water does not reach the first floor."),
        ("Pipe burst, water wasted", "A water pipeline has burst near the crossing and clean water is being wasted."),
    ],
    "WATER_CONTAMINATION": [("Dirty drinking water", "Tap water is yellow and smelly. Children have fallen ill. Contaminated supply suspected.")],
    "DRAIN_CLOGGED": [("Drain clogged with plastic", "The nala along the colony road is clogged with plastic and silt.")],
    "WATERLOGGING": [("Waterlogging after rain", "Rain water is standing on the road for two days after rain. Mosquitoes breeding.")],
    "STREETLIGHT_FAULT": [
        ("Streetlight not working", "Three street lights on our road are not working. The street is completely dark at night."),
        ("ਸਟਰੀਟ ਲਾਈਟ ਬੰਦ", "ਗਲੀ ਦੀਆਂ ਸਟਰੀਟ ਲਾਈਟਾਂ ਇੱਕ ਹਫ਼ਤੇ ਤੋਂ ਬੰਦ ਹਨ।"),
        ("स्ट्रीट लाइट खराब", "पार्क के पास की स्ट्रीट लाइट कई दिनों से खराब है, रात को अंधेरा रहता है।"),
    ],
    "ELECTRIC_HAZARD": [("Exposed live wire on pole", "An open wire is hanging from the streetlight pole. Danger of electric shock to children.")],
    "STRAY_ANIMALS": [("Stray dogs attacking", "Pack of stray dogs in the colony chasing children and two-wheelers."),
                      ("Cattle on road", "Stray cattle sitting on the main road causing traffic problems.")],
    "MOSQUITO_FOGGING": [("Fogging required", "Many mosquitoes in the area and dengue cases reported. Please arrange fogging.")],
    "TREE_FALLEN": [("Tree branch fallen on road", "A large tree branch has fallen and is blocking half of the road.")],
    "PARK_MAINTENANCE": [("Park swings broken", "Swings in the colony park are broken and grass has not been cut for months.")],
    "ENCROACHMENT": [("Encroachment on footpath", "Shopkeepers have encroached the footpath with goods; pedestrians walk on the road.")],
    "BDA_AREA_ISSUE": [("Street light issue in BDA colony", "Streetlights not working in the BDA developed urban estate colony.")],
}

# Relative weights (demo only).
CATEGORY_WEIGHTS = {"GARBAGE_NOT_COLLECTED": 14, "GARBAGE_DUMP": 12, "STREET_SWEEPING": 4, "DEAD_ANIMAL": 2, "POTHOLE": 10,
                    "ROAD_DAMAGE": 5, "SEWER_BLOCKAGE": 12, "SEWER_OVERFLOW": 5, "WATER_SUPPLY": 8, "WATER_CONTAMINATION": 2,
                    "DRAIN_CLOGGED": 4, "WATERLOGGING": 3, "STREETLIGHT_FAULT": 11, "ELECTRIC_HAZARD": 1, "STRAY_ANIMALS": 5,
                    "MOSQUITO_FOGGING": 3, "TREE_FALLEN": 2, "PARK_MAINTENANCE": 2, "ENCROACHMENT": 3, "BDA_AREA_ISSUE": 1}
DEPT_SPEED = {"SANITATION": 0.7, "ROADS": 1.7, "WATER_SEWER": 1.1, "STREETLIGHT": 0.9, "HEALTH": 1.0, "HORTICULTURE": 1.2, "ENFORCEMENT": 1.5}
# Relative complaint volume per ward (demo pattern with a few hotspots); sized to the number of wards at runtime.
HOTSPOT_WARDS = {6: 3.0, 7: 2.4, 18: 2.2, 24: 2.6, 31: 2.0, 42: 1.8}


def ward_weights(n: int) -> list[float]:
    return [(3 + (k * 7) % 9) * HOTSPOT_WARDS.get(k, 1.0) for k in range(1, n + 1)]


def _now() -> datetime:
    return datetime.now(UTC)


def _name(rng: random.Random) -> str:
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def _point_in(rng: random.Random, ward: Ward) -> tuple[float, float]:
    minx, miny, maxx, maxy = to_shape(ward.boundary).bounds
    m = 0.0015
    return rng.uniform(miny + m, maxy - m), rng.uniform(minx + m, maxx - m)


def seed_users(db: Session, rng: random.Random) -> dict:
    roles = {r.code: r for r in db.scalars(select(Role))}
    depts = {d.code: d for d in db.scalars(select(Department))}
    wards = list(db.scalars(select(Ward).order_by(Ward.number)))
    hashes = {k: hash_password(v) for k, v in PASSWORDS.items()}
    users: dict = {"heads": {}, "field": {}, "citizens": []}

    def mk(email, name, role, **kw):
        u = User(email=f"{email}@{DOMAIN}", full_name=name, password_hash=hashes[role], role_id=roles[role].id, is_demo=True, **kw)
        db.add(u)
        return u

    users["admin"] = mk("admin", "Demo Platform Administrator", R.SUPER_ADMIN, designation="System Administrator (Demo)")
    users["mayor"] = mk("mayor", "Demo Mayor (Fictional)", R.MAYOR, designation="Mayor (Demo account)")
    users["commissioner"] = mk("commissioner", "Demo Commissioner (Fictional)", R.COMMISSIONER, designation="Municipal Commissioner (Demo account)")
    users["auditor"] = mk("auditor", "Demo Auditor (Fictional)", R.AUDITOR, designation="Internal Auditor (Demo account)")
    for code, d in depts.items():
        slug = code.lower().replace("_", "")
        users["heads"][code] = mk(f"head.{slug}", f"{_name(rng)} (Demo)", R.DEPARTMENT_HEAD, department_id=d.id,
                                  designation=f"Head — {d.name}")
        users["field"][code] = [mk(f"fo.{slug}{i}", f"{_name(rng)} (Demo)", R.FIELD_OFFICER, department_id=d.id,
                                   designation=f"Field Officer — {d.name}", ward_id=wards[(i * 5 + len(code)) % len(wards)].id,
                                   phone=f"91100{rng.randint(10000, 99999)}", whatsapp_opt_in=True) for i in (1, 2)]
    users["councillors"] = {}
    for w in wards:
        users["councillors"][w.number] = mk(f"councillor.w{w.number:02d}", f"{_name(rng)} (Demo)", R.COUNCILLOR, ward_id=w.id,
                                            designation=f"Councillor, Ward {w.number:02d} (Demo)",
                                            phone=f"92000000{w.number:02d}", whatsapp_opt_in=True)
    main = mk("citizen", "Demo Citizen (Fictional)", R.CITIZEN, phone="9000000001", ward_id=wards[5].id)
    users["citizens"].append(main)
    for i in range(2, 41):
        users["citizens"].append(mk(f"citizen{i:02d}", f"{_name(rng)} (Demo)", R.CITIZEN, phone=f"90000{rng.randint(10000, 99999)}",
                                    ward_id=rng.choice(wards).id))
    db.flush()
    for c in users["citizens"]:
        db.add(CitizenProfile(user_id=c.id, ward_id=c.ward_id, address_line="Fictional address (demo)", consent_version="2026-12-v1",
                              consent_at=_now(), notification_preferences={"in_app": True, "email": False, "sms": c is main, "whatsapp": c is main},
                              is_demo=True))
    return users


def seed_complaints(db: Session, rng: random.Random, users: dict, count: int = 1600, days: int = 150) -> None:
    cats = {c.code: c for c in db.scalars(select(ComplaintCategory))}
    depts = {d.id: d for d in db.scalars(select(Department))}
    wards = list(db.scalars(select(Ward).order_by(Ward.number)))
    specs = [CategorySpec(c.code, c.name, depts[c.department_id].code if c.department_id else None, c.default_priority, c.keywords)
             for c in cats.values()]
    codes = list(CATEGORY_WEIGHTS)
    weights = [CATEGORY_WEIGHTS[c] for c in codes]
    now = _now()
    used_refs: set[str] = set()
    wweights = ward_weights(len(wards))

    for i in range(count):
        # Increasing volume towards the present (demo trend), plus a cluster in the last 10 days.
        age_days = days * (rng.random() ** 1.35)
        created = now - timedelta(days=age_days, minutes=rng.randint(0, 600))
        code = rng.choices(codes, weights)[0]
        cat = cats[code]
        title, desc = rng.choice(TEMPLATES[code])
        ward = rng.choices(wards, wweights)[0]
        lat, lng = _point_in(rng, ward)
        citizen = users["citizens"][0] if i % 37 == 0 else rng.choice(users["citizens"][1:])
        suggestion = rules.classify(title, desc, specs)
        suggestion.update({"fallback_reason": "LLM provider not configured", "advisory": True, "possible_duplicates": [],
                           "generated_at": created.isoformat(), "suggested_category_name": cats.get(suggestion["category_code"]).name
                           if suggestion.get("category_code") in cats else None})
        dept = depts.get(cat.department_id)
        speed = DEPT_SPEED.get(dept.code, 1.0) if dept else 1.0
        while True:
            ref = f"B360-{created:%y%m}-" + "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(5))
            if ref not in used_refs:
                used_refs.add(ref)
                break
        c = Complaint(reference_no=ref, title=title, description=desc, department_id=cat.department_id, ward_id=ward.id,
                      citizen_id=citizen.id, status=S.SUBMITTED, priority=suggestion["priority"], authority=cat.authority,
                      ai_suggestion=suggestion, latitude=lat, longitude=lng,
                      location=from_shape(Point(lng, lat), srid=4326), address_text=f"Near {rng.choice(['market', 'gurdwara', 'school', 'park', 'chowk', 'temple', 'water tank'])}, {ward.name} (fictional)",
                      source="B360_WEB", is_demo=True, created_at=created, updated_at=created,
                      sla_due_at=created + timedelta(hours=cat.sla_hours))
        db.add(c)
        db.flush()
        hist = [(None, S.SUBMITTED, citizen, "Complaint submitted", created, True)]

        def at(base: datetime, lo_h: float, hi_h: float) -> datetime:
            return base + timedelta(hours=rng.uniform(lo_h, hi_h) * speed)

        t = at(created, 0.3, 6)
        if t > now or (age_days < 0.4 and rng.random() < 0.7):
            _finish(db, c, hist, now)
            continue
        head = users["heads"].get(dept.code) if dept else users["commissioner"]
        head = head or users["commissioner"]
        # Routing: usually the citizen chose the category (routed at once); otherwise the head reviewed the AI suggestion.
        auto = cat.authority == "MC" and rng.random() < 0.75
        c.category_id = cat.id
        if auto:
            t = created
            c.triaged_at = c.first_response_at = t
            c.routed_automatically = True
            hist.append((S.SUBMITTED, S.SUBMITTED, None, f"Routed to {dept.name} (category chosen by the citizen)", t, True))
        else:
            c.triaged_at = c.ai_reviewed_at = c.first_response_at = t
            c.ai_reviewed_by_id = head.id
        if cat.authority != "MC" or rng.random() < 0.035:
            reason = ("This location is in a BDA-developed area. Please submit via BDA e-Services grievance portal."
                      if cat.authority != "MC" else "Duplicate of an existing complaint at the same location.")
            hist.append((S.SUBMITTED, S.REJECTED, head, reason, t, True))
            c.status, c.closed_at = S.REJECTED, t
            _finish(db, c, hist, now)
            continue
        field = rng.choice(users["field"][dept.code])
        t_assign = t + (timedelta(seconds=rng.randint(2, 30)) if auto else timedelta(minutes=rng.randint(5, 240)))
        if t_assign > now:
            _finish(db, c, hist, now)
            continue
        start_window = min(max(cat.sla_hours * 0.25, 2.0), 24.0)
        c.start_due_at = min(t_assign + timedelta(hours=start_window), c.sla_due_at)
        if auto:
            reason = f"Automatic (new complaint): on duty, {rng.randint(0, 6)} open jobs"
            db.add(ComplaintAssignment(complaint_id=c.id, assignee_id=field.id, assigned_by_id=None, method="AUTO", reason=reason,
                                       department_id=dept.id, due_at=c.sla_due_at, created_at=t_assign, updated_at=t_assign))
            hist.append((S.SUBMITTED, S.ASSIGNED, None, f"Assigned automatically to {field.full_name} ({reason.split(': ', 1)[1]})", t_assign, True))
        else:
            db.add(ComplaintAssignment(complaint_id=c.id, assignee_id=field.id, assigned_by_id=head.id, method="MANUAL",
                                       reason=f"Assigned by {head.full_name}", department_id=dept.id, due_at=c.sla_due_at,
                                       created_at=t_assign, updated_at=t_assign))
            hist.append((S.SUBMITTED, S.ASSIGNED, head, f"Assigned to {field.full_name}", t_assign, True))
        c.current_assignee_id = field.id
        c.status = S.ASSIGNED
        t_start = at(t_assign, 0.3, 8)
        if t_start > now:
            # Not started yet: the scheduled run has already reminded (and, after a second window, reassigned) where due.
            flags = {}
            if c.start_due_at < now:
                flags["start_reminded_at"] = c.start_due_at.isoformat()
                if c.start_due_at + timedelta(hours=start_window) < now:
                    flags["auto_reassigned"] = True
            c.workflow_flags = flags
            _finish(db, c, hist, now)
            continue
        hist.append((S.ASSIGNED, S.IN_PROGRESS, field, "Work started", t_start, True))
        c.status = S.IN_PROGRESS
        c.work_started_at = t_start
        t_sub = t_start + timedelta(hours=cat.sla_hours * rng.betavariate(2.2, 3.2) * 1.15 * speed)
        if t_sub > now:
            _finish(db, c, hist, now)
            continue
        councillor = users["councillors"].get(ward.number)
        hist.append((S.IN_PROGRESS, S.PENDING_APPROVAL, field,
                     "Work completed — waiting for the citizen or ward councillor to confirm: work done, after-work photo attached", t_sub, True))
        c.status = S.PENDING_APPROVAL
        c.confirm_requested_at = t_sub
        t_app = at(t_sub, 1, 30)
        if t_app > now:
            _pending_flags(c, now)
            _finish(db, c, hist, now)
            continue
        if rng.random() < 0.06:
            by, label = (citizen, "Citizen") if rng.random() < 0.6 or not councillor else (councillor, "Ward councillor")
            hist.append((S.PENDING_APPROVAL, S.IN_PROGRESS, by, f"{label} says it is not fixed: the problem is still there", t_app, True))
            c.status, c.rework_count, c.confirm_requested_at = S.IN_PROGRESS, 1, None
            t_sub = at(t_app, 4, 30)
            if t_sub > now:
                _finish(db, c, hist, now)
                continue
            hist.append((S.IN_PROGRESS, S.PENDING_APPROVAL, field, "Work completed again — new after-work photo attached", t_sub, True))
            c.confirm_requested_at = t_sub
            t_app = at(t_sub, 1, 30)
            if t_app > now:
                c.status = S.PENDING_APPROVAL
                _pending_flags(c, now)
                _finish(db, c, hist, now)
                continue
        c.resolved_at, c.confirmed_at = t_sub, t_app
        if rng.random() < 0.55 or not councillor:
            # The citizen confirmed in the app (and rated the service at the same time).
            satisfied_rating = rng.choice([4, 5, 5, 3])
            c.confirmed_by_id, c.confirmation_method = citizen.id, "CITIZEN"
            hist.append((S.PENDING_APPROVAL, S.CLOSED, citizen, "Citizen confirmed the work is done", t_app, True))
            c.status, c.closed_at = S.CLOSED, t_app
            db.add(Feedback(complaint_id=c.id, citizen_id=citizen.id, rating=satisfied_rating, satisfied=True, is_demo=True,
                            created_at=t_app, updated_at=t_app))
            _finish(db, c, hist, now)
            continue
        c.confirmed_by_id, c.confirmation_method = councillor.id, "COUNCILLOR"
        hist.append((S.PENDING_APPROVAL, S.RESOLVED, councillor, "Ward councillor confirmed the work is done", t_app, True))
        c.status = S.RESOLVED
        t_fb = t_app + timedelta(hours=rng.uniform(3, 96))
        if t_fb <= now and rng.random() < 0.7:
            satisfied = rng.random() < (0.9 if speed < 1.2 else 0.72)
            rating = rng.choice([4, 5, 5]) if satisfied else rng.choice([1, 2, 2, 3])
            db.add(Feedback(complaint_id=c.id, citizen_id=citizen.id, rating=rating, satisfied=satisfied, is_demo=True,
                            comment=None if satisfied else "Problem has come back.", created_at=t_fb, updated_at=t_fb))
            if satisfied:
                hist.append((S.RESOLVED, S.CLOSED, citizen, "Citizen confirmed resolution", t_fb, True))
                c.status, c.closed_at = S.CLOSED, t_fb
            else:
                hist.append((S.RESOLVED, S.REOPENED, citizen, "Citizen reopened: Problem has come back.", t_fb, True))
                c.status, c.resolved_at, c.current_assignee_id = S.REOPENED, None, None
                c.confirmed_at = c.confirmed_by_id = c.confirmation_method = c.confirm_requested_at = None
        elif t_app + timedelta(days=7) <= now:
            hist.append((S.RESOLVED, S.CLOSED, None, "Auto-closed: no feedback within 7 days", t_app + timedelta(days=7), True))
            c.status, c.closed_at = S.CLOSED, t_app + timedelta(days=7)
        _finish(db, c, hist, now)


def _pending_flags(c: Complaint, now: datetime) -> None:
    """Reminders the scheduled run would already have sent for work waiting for confirmation."""
    waited_h = (now - c.confirm_requested_at).total_seconds() / 3600
    sent = min(3, int(waited_h // 24))
    if sent:
        c.workflow_flags = {"confirm_reminders": sent,
                            "last_confirm_reminder_at": (c.confirm_requested_at + timedelta(hours=24 * sent)).isoformat(),
                            **({"confirm_escalated_at": (c.confirm_requested_at + timedelta(hours=96)).isoformat()} if waited_h >= 96 else {})}


def _finish(db: Session, c: Complaint, hist: list, now: datetime) -> None:
    for frm, to, actor, note, ts, public in hist:
        db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=frm, to_status=to, changed_by_id=actor.id if actor else None,
                                      note=note, is_public=public, created_at=ts, updated_at=ts))
    c.updated_at = hist[-1][4]
    if c.status in S.OPEN and c.sla_due_at and c.sla_due_at < now:
        over = (now - c.sla_due_at).total_seconds() / 3600
        c.escalation_level = 2 if over >= 24 else 1
        c.last_escalated_at = c.sla_due_at + timedelta(hours=24 if over >= 24 else 0)


def seed_showcase(db: Session, users: dict) -> None:
    """A few complaints for the main demo citizen in well-defined states for the live walkthrough."""
    cats = {c.code: c for c in db.scalars(select(ComplaintCategory))}
    main = users["citizens"][0]
    now = _now()
    cat = cats["STREETLIGHT_FAULT"]
    head = users["heads"]["STREETLIGHT"]
    fo = users["field"]["STREETLIGHT"][0]
    ward = db.get(Ward, main.ward_id)
    lat, lng = _point_in(random.Random(7), ward)
    created = now - timedelta(days=2, hours=3)
    c = Complaint(reference_no="B360-DEMO-RSLV1", title="Streetlights not working near Sample Park",
                  description="Four streetlights on the park road are not working for a week. The road is dark at night.",
                  category_id=cat.id, department_id=cat.department_id, ward_id=ward.id, citizen_id=main.id, status=S.RESOLVED,
                  priority="MEDIUM", authority="MC", latitude=lat, longitude=lng, location=from_shape(Point(lng, lat), srid=4326),
                  address_text="Park Road, Sample Ward 06 (fictional)", source="B360_WEB", is_demo=True, created_at=created,
                  triaged_at=created + timedelta(hours=2), ai_reviewed_at=created + timedelta(hours=2), ai_reviewed_by_id=head.id,
                  first_response_at=created + timedelta(hours=2), current_assignee_id=fo.id,
                  sla_due_at=created + timedelta(hours=cat.sla_hours), resolved_at=now - timedelta(hours=9),
                  start_due_at=created + timedelta(hours=8), work_started_at=created + timedelta(hours=20),
                  confirm_requested_at=now - timedelta(hours=9), confirmed_at=now - timedelta(hours=5),
                  confirmed_by_id=users["councillors"][ward.number].id, confirmation_method="COUNCILLOR",
                  ai_suggestion={"category_code": "STREETLIGHT_FAULT", "priority": "MEDIUM", "confidence": 0.82, "provider": "rules",
                                 "model": rules.RULES_VERSION, "reasons": ["Matched keywords: streetlight, street light"], "advisory": True,
                                 "summary": "Streetlights not working near Sample Park.", "possible_duplicates": []})
    db.add(c)
    db.flush()
    db.add(ComplaintAssignment(complaint_id=c.id, assignee_id=fo.id, assigned_by_id=head.id, department_id=cat.department_id,
                               method="MANUAL", reason=f"Assigned by {head.full_name}", created_at=created + timedelta(hours=2)))
    steps = [(None, S.SUBMITTED, main, "Complaint submitted", created), (S.SUBMITTED, S.ASSIGNED, head, f"Assigned to {fo.full_name}", created + timedelta(hours=2)),
             (S.ASSIGNED, S.IN_PROGRESS, fo, "Work started", created + timedelta(hours=20)),
             (S.IN_PROGRESS, S.PENDING_APPROVAL, fo, "Work completed — waiting for the citizen or ward councillor to confirm: replaced 4 LED fittings",
              now - timedelta(hours=9)),
             (S.PENDING_APPROVAL, S.RESOLVED, users["councillors"][ward.number], "Ward councillor confirmed the work is done", now - timedelta(hours=5))]
    for frm, to, actor, note, ts in steps:
        db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=frm, to_status=to, changed_by_id=actor.id, note=note, created_at=ts, updated_at=ts))
    db.add(Comment(complaint_id=c.id, author_id=fo.id, body="Replaced four LED fittings; all lights tested at dusk.", is_internal=False,
                   created_at=now - timedelta(hours=9)))
    db.add(Notification(user_id=main.id, title="Complaint B360-DEMO-RSLV1 confirmed resolved",
                        body="The ward councillor confirmed the work is done. If it is not fixed, you can reopen it within 7 days.",
                        link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id))


# --------------------------------------------------------------- sanitation

def seed_sanitation(db: Session, rng: random.Random, users: dict) -> None:
    wards = list(db.scalars(select(Ward).order_by(Ward.number)))
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    workers = []
    n_w = len(wards)
    for i in range(1, n_w * 3 + 1):
        w = wards[(i - 1) % n_w]
        role = "DRIVER" if i <= n_w else ("SUPERVISOR" if i <= n_w + 10 else "SWEEPER")
        workers.append(SanitationWorker(employee_code=f"DEMO-SW-{i:03d}", full_name=f"{_name(rng)} (Demo)", role=role, ward_id=w.id, is_demo=True))
    db.add_all(workers)
    db.flush()
    types = ["TIPPER", "TIPPER", "COMPACTOR", "TRACTOR_TROLLEY", "E_RICKSHAW"]
    vehicles = []
    for i, w in enumerate(wards, start=1):
        status = "MAINTENANCE" if i in (4, 9, 23, 37) else "ACTIVE"
        v = SanitationVehicle(registration_no=f"DEMO-VEH-{i:02d}", vehicle_type=types[i % len(types)], capacity_kg=rng.choice([800, 1200, 3000, 5000]),
                              ward_id=w.id, driver_id=workers[i - 1].id, status=status, gps_source="SIMULATED" if status == "ACTIVE" else "NONE",
                              is_demo=True)
        vehicles.append(v)
    db.add_all(vehicles)
    db.flush()
    for i, (w, v) in enumerate(zip(wards, vehicles), start=1):
        minx, miny, maxx, maxy = to_shape(w.boundary).bounds
        pts = []
        for k in range(7):
            fx = 0.15 + 0.7 * (k / 6)
            fy = 0.25 + 0.5 * (k % 2) + rng.uniform(-0.08, 0.08)
            pts.append((minx + fx * (maxx - minx), miny + fy * (maxy - miny)))
        db.add(Route(code=f"DEMO-RT-{i:02d}", name=f"{w.name} primary collection route", ward_id=w.id, vehicle_id=v.id,
                     path=from_shape(LineString(pts), srid=4326), schedule_days=["MON", "TUE", "WED", "THU", "FRI", "SAT"],
                     shift_start=time(6, 30), shift_end=time(13, 0),
                     stops=[{"name": f"Stop {k + 1}", "lat": round(p[1], 6), "lng": round(p[0], 6)} for k, p in enumerate(pts)], is_demo=True))
    db.flush()
    routes = list(db.scalars(select(Route).order_by(Route.code)))
    for d in range(30, 0, -1):
        day = today - timedelta(days=d)
        if day.weekday() == 6:
            continue
        for r in routes:
            v = next(x for x in vehicles if x.id == r.vehicle_id)
            roll = rng.random()
            ward_no = int(r.code[-2:])
            miss_p = 0.12 if ward_no in (6, 7) else 0.04
            status = "MISSED" if (v.status != "ACTIVE" and rng.random() < 0.5) or roll < miss_p else ("PARTIAL" if roll < miss_p + 0.1 else "COMPLETED")
            start = datetime.combine(day, time(6, 30), tzinfo=timezone(timedelta(hours=5, minutes=30))) + timedelta(minutes=rng.randint(-10, 50))
            db.add(CollectionLog(route_id=r.id, vehicle_id=v.id, ward_id=r.ward_id, collection_date=day, status=status,
                                 started_at=None if status == "MISSED" else start,
                                 completed_at=None if status == "MISSED" else start + timedelta(minutes=rng.randint(180, 380)),
                                 stops_covered=0 if status == "MISSED" else (7 if status == "COMPLETED" else rng.randint(3, 5)),
                                 weight_kg=None if status == "MISSED" else round(rng.uniform(600, 2400), 0),
                                 notes={"MISSED": "Vehicle unavailable (demo)", "PARTIAL": "Route partially covered (demo)"}.get(status),
                                 is_demo=True))
    for d in range(14, -1, -1):
        day = today - timedelta(days=d)
        if day.weekday() == 6:
            continue
        for w in workers:
            roll = rng.random()
            status = "PRESENT" if roll < 0.86 else ("LATE" if roll < 0.92 else ("LEAVE" if roll < 0.95 else "ABSENT"))
            check_in = None
            if status in ("PRESENT", "LATE"):
                check_in = datetime.combine(day, time(6, 0), tzinfo=timezone(timedelta(hours=5, minutes=30))) + timedelta(
                    minutes=rng.randint(0, 25) if status == "PRESENT" else rng.randint(40, 90))
            db.add(WorkerAttendance(worker_id=w.id, attendance_date=day, status=status, check_in_at=check_in, source="DEMO", is_demo=True))


# ------------------------------------------------------------ infrastructure

ASSET_PREFIX = {"STREETLIGHT": "SL", "ROAD": "RD", "SEWER_LINE": "SW", "MANHOLE": "MH", "DRAIN": "DR", "WATER_PIPELINE": "WP", "WATER_TANK": "WT"}


def seed_infrastructure(db: Session, rng: random.Random, users: dict) -> None:
    wards = list(db.scalars(select(Ward).order_by(Ward.number)))
    depts = {d.code: d for d in db.scalars(select(Department))}
    spec = [("STREETLIGHT", "STREETLIGHT", 60), ("ROAD", "ROADS", 18), ("SEWER_LINE", "WATER_SEWER", 12), ("MANHOLE", "WATER_SEWER", 20),
            ("DRAIN", "WATER_SEWER", 10), ("WATER_PIPELINE", "WATER_SEWER", 8), ("WATER_TANK", "WATER_SEWER", 3)]
    assets = []
    n = 0
    for atype, dcode, count in spec:
        for i in range(count):
            n += 1
            w = rng.choice(wards)
            lat, lng = _point_in(rng, w)
            if atype in ("ROAD", "SEWER_LINE", "DRAIN", "WATER_PIPELINE"):
                geom = LineString([(lng, lat), (lng + rng.uniform(-0.006, 0.006), lat + rng.uniform(-0.004, 0.004))])
            else:
                geom = Point(lng, lat)
            cond = rng.choices(["GOOD", "FAIR", "POOR", "CRITICAL"], [50, 30, 15, 5])[0]
            a = InfrastructureAsset(asset_code=f"DEMO-{ASSET_PREFIX[atype]}-{i + 1:03d}", asset_type=atype,
                                    name=f"{atype.replace('_', ' ').title()} {i + 1} — {w.name} (demo)", ward_id=w.id,
                                    department_id=depts[dcode].id, latitude=lat, longitude=lng, geom=from_shape(geom, srid=4326),
                                    condition=cond, installed_on=date(rng.randint(2005, 2023), rng.randint(1, 12), 1),
                                    last_inspected_at=_now() - timedelta(days=rng.randint(5, 400)),
                                    attributes={"length_m": rng.randint(80, 900)} if isinstance(geom, LineString) else {"wattage": 40} if atype == "STREETLIGHT" else {},
                                    is_demo=True)
            assets.append(a)
    db.add_all(assets)
    db.flush()
    issue_types = {"STREETLIGHT": "STREETLIGHT_FAULT", "ROAD": "POTHOLE", "SEWER_LINE": "SEWER_BLOCKAGE", "MANHOLE": "MANHOLE_COVER_MISSING",
                   "DRAIN": "DRAIN_SILTING", "WATER_PIPELINE": "PIPE_LEAK", "WATER_TANK": "TANK_CLEANING_DUE"}
    for i in range(45):
        a = rng.choice([x for x in assets if x.condition in ("POOR", "CRITICAL")] or assets)
        reported = _now() - timedelta(days=rng.uniform(0, 60))
        status = rng.choices(["OPEN", "INSPECTED", "IN_REPAIR", "RESOLVED"], [25, 20, 20, 35])[0]
        fo = rng.choice(users["field"][{"STREETLIGHT": "STREETLIGHT", "ROAD": "ROADS"}.get(a.asset_type, "WATER_SEWER")])
        db.add(InfrastructureIssue(
            reference_no=f"DEMO-INF-{i + 1:04d}", record_type="DEFECT", issue_type=issue_types[a.asset_type], asset_id=a.id, ward_id=a.ward_id,
            department_id=a.department_id, severity="HIGH" if a.condition == "CRITICAL" else rng.choice(["LOW", "MEDIUM", "MEDIUM", "HIGH"]),
            status=status, description=f"{issue_types[a.asset_type].replace('_', ' ').capitalize()} reported at {a.name}.",
            latitude=a.latitude, longitude=a.longitude, location=from_shape(Point(a.longitude, a.latitude), srid=4326),
            reported_by_id=fo.id, inspected_by_id=fo.id if status != "OPEN" else None,
            inspected_at=reported + timedelta(hours=rng.randint(4, 72)) if status != "OPEN" else None,
            inspection_notes="Site inspected; repair scope recorded (demo)." if status != "OPEN" else None,
            resolved_at=reported + timedelta(days=rng.uniform(2, 15)) if status == "RESOLVED" else None,
            resolution_notes="Repair completed (demo)." if status == "RESOLVED" else None,
            cost_estimate=Decimal(rng.randint(5, 250) * 1000), is_demo=True, created_at=reported, updated_at=reported))


# ----------------------------------------------------------------- projects

PROJECTS = [
    ("Sample LED streetlight retrofit — Demo Zone A", "STREETLIGHT", 1, 18_500_000, 210, 0.92),
    ("Sample sewer line replacement — Sample Ward 06", "WATER_SEWER", 6, 42_000_000, 330, 0.55),
    ("Sample road resurfacing — Sample Ward 07 main road", "ROADS", 7, 26_000_000, 180, 0.38),
    ("Sample storm-water drain desilting programme", "WATER_SEWER", 2, 7_500_000, 90, 1.0),
    ("Sample neighbourhood park upgrade — Sample Ward 10", "HORTICULTURE", 10, 9_800_000, 150, 0.7),
    ("Sample secondary waste transfer point", "SANITATION", 3, 15_000_000, 240, 0.2),
    ("Sample water pipeline extension — Sample Ward 11", "WATER_SEWER", 11, 33_000_000, 300, 0.64),
    ("Sample footpath & junction improvement — Demo Zone B", "ROADS", 5, 21_000_000, 200, 0.81),
    ("Sample public toilet rehabilitation (8 units)", "SANITATION", 8, 6_400_000, 120, 1.0),
    ("Sample encroachment-free market corridor", "ENFORCEMENT", 4, 3_200_000, 100, 0.45),
]


def seed_projects(db: Session, rng: random.Random, users: dict) -> None:
    depts = {d.code: d for d in db.scalars(select(Department))}
    wards = {w.number: w for w in db.scalars(select(Ward))}
    today = date.today()
    for i, (name, dcode, wno, budget, duration, progress_target) in enumerate(PROJECTS, start=1):
        start = today - timedelta(days=int(duration * rng.uniform(0.4, 1.1)))
        planned_end = start + timedelta(days=duration)
        elapsed_frac = min(1.0, (today - start).days / duration)
        progress = int(min(100, progress_target * 100))
        status = "COMPLETED" if progress >= 100 else ("ON_HOLD" if i == 6 else "IN_PROGRESS")
        lat, lng = _point_in(rng, wards[wno])
        p = MunicipalProject(code=f"DEMO-PRJ-{i:03d}", name=name, description="Fictional project for demonstration. Not a real municipal work.",
                             department_id=depts[dcode].id, ward_id=wards[wno].id,
                             contractor_name=f"Demo Contractor {chr(64 + i)} (fictional)", sanctioned_budget=Decimal(budget),
                             status=status, start_date=start, planned_end_date=planned_end,
                             actual_end_date=planned_end + timedelta(days=rng.randint(-10, 40)) if status == "COMPLETED" else None,
                             progress_percent=progress, latitude=lat, longitude=lng, is_public=True, data_source="DEMO", is_demo=True)
        db.add(p)
        db.flush()
        titles = ["Survey & design approval", "Work order issued", "Site mobilisation", "50% physical progress", "Completion & handover"]
        for k, t in enumerate(titles):
            pdate = start + timedelta(days=int(duration * [0.08, 0.15, 0.25, 0.6, 1.0][k]))
            threshold = [5, 10, 20, 50, 100][k]
            done = progress >= threshold
            actual = pdate + timedelta(days=rng.randint(-5, 25)) if done else None
            if actual and actual > today:
                actual = today
            st = "DONE" if done else ("DELAYED" if pdate < today else "PENDING")
            db.add(ProjectMilestone(project_id=p.id, title=t, sequence=k + 1, planned_date=pdate, actual_date=actual, status=st, is_demo=True))
        spent = Decimal(0)
        for m in range(max(1, int(progress / 15))):
            amt = Decimal(int(budget * rng.uniform(0.06, 0.13)))
            if spent + amt > Decimal(budget) * Decimal(progress) / 100 + Decimal(budget) * Decimal("0.05"):
                break
            spent += amt
            db.add(ProjectExpenditure(project_id=p.id, amount=amt, spent_on=start + timedelta(days=int((m + 1) * duration * 0.12)),
                                      description=f"Running bill {m + 1} (demo)", voucher_ref=f"DEMO-RB-{i:02d}-{m + 1}", is_demo=True))
        for u in range(3):
            pct = max(0, progress - (2 - u) * rng.randint(5, 15))
            ts = datetime.combine(today - timedelta(days=(2 - u) * 20 + rng.randint(0, 6)), time(11, 0), tzinfo=UTC)
            db.add(ProjectUpdate(project_id=p.id, author_id=users["heads"][dcode].id, progress_percent=pct,
                                 note=["Work progressing as per schedule (demo).", "Material delivered at site (demo).",
                                       "Inspection by department head completed (demo)."][u], is_public=True, is_demo=True,
                                 created_at=ts, updated_at=ts))
        _ = elapsed_frac


def seed_ward_proposals(db: Session, rng: random.Random, users: dict) -> None:
    """Fictional councillor proposals in every stage, so the Mayor's approval queue and the councillor's reporting are visible."""
    depts = {d.code: d for d in db.scalars(select(Department))}
    wards = {w.number: w for w in db.scalars(select(Ward))}
    mayor = users["mayor"]
    today = date.today()
    now = _now()
    year = today.year

    def make(wno, n, name, dcode, cost, days, ago, status, *, sanction=None, progress=0, note=None, justification=None, fund=None, spend=()):
        c = users["councillors"].get(wno)
        if not c:
            return None
        start = today - timedelta(days=ago) if status == "APPROVED" else today + timedelta(days=21)
        end = start + timedelta(days=days)
        lat, lng = _point_in(rng, wards[wno])
        proposed = now - timedelta(days=ago + 20 if status == "APPROVED" else rng.randint(2, 9))
        pr = MunicipalProject(code=f"W{wno:02d}-P{year}-{n:03d}", name=name, ward_id=wards[wno].id, department_id=depts[dcode].id,
                              description="Fictional ward project proposed by the demo councillor. Not a real municipal work.",
                              justification=justification or "Residents have raised this repeatedly in ward meetings (demo).",
                              estimated_cost=Decimal(cost), sanctioned_budget=Decimal(sanction) if sanction else None,
                              status="IN_PROGRESS" if status == "APPROVED" and progress else "PLANNED", progress_percent=progress,
                              start_date=start, planned_end_date=end, latitude=lat, longitude=lng, is_public=False,
                              data_source="COUNCILLOR_PROPOSAL", is_demo=True, approval_status=status,
                              proposed_by_id=c.id, proposed_at=proposed,
                              decided_by_id=mayor.id if status in ("APPROVED", "RETURNED", "REJECTED") else None,
                              decided_at=proposed + timedelta(days=4) if status in ("APPROVED", "RETURNED", "REJECTED") else None,
                              decision_note=note)
        db.add(pr)
        db.flush()
        for k, (t, frac) in enumerate([("Estimate and technical sanction", 0.1), ("Work order issued", 0.25), ("Work on site", 0.7),
                                       ("Completion and handover", 1.0)], start=1):
            pd = start + timedelta(days=int(days * frac))
            done = status == "APPROVED" and progress >= [10, 25, 70, 100][k - 1]
            db.add(ProjectMilestone(project_id=pr.id, title=t, sequence=k, planned_date=pd, actual_date=min(pd + timedelta(days=rng.randint(0, 9)), today) if done else None,
                                    status="DONE" if done else "PENDING", is_demo=True))
        db.add(ProjectFundRequest(project_id=pr.id, kind="INITIAL", amount_requested=Decimal(cost), purpose="Initial sanction for the proposed work",
                                  status={"APPROVED": "APPROVED", "REJECTED": "REJECTED"}.get(status, "PENDING"),
                                  approved_amount=Decimal(sanction) if sanction else None, requested_by_id=c.id,
                                  decided_by_id=pr.decided_by_id if status in ("APPROVED", "REJECTED") else None,
                                  decided_at=pr.decided_at if status in ("APPROVED", "REJECTED") else None, decision_note=note if status != "RETURNED" else None,
                                  is_demo=True, created_at=proposed, updated_at=proposed))
        for i, (amt, what, d_ago) in enumerate(spend, start=1):
            db.add(ProjectExpenditure(project_id=pr.id, amount=Decimal(amt), spent_on=today - timedelta(days=d_ago), description=f"{what} (demo)",
                                      voucher_ref=f"DEMO-W{wno:02d}-{n}-{i}", recorded_by_id=c.id, is_demo=True))
        if progress:
            ts = now - timedelta(days=3)
            db.add(ProjectUpdate(project_id=pr.id, author_id=c.id, progress_percent=progress, is_public=False, is_demo=True, created_at=ts, updated_at=ts,
                                 note="Site visited with the junior engineer; work progressing (demo)."))
        if fund:
            db.add(ProjectFundRequest(project_id=pr.id, kind="ADDITIONAL", amount_requested=Decimal(fund[0]), purpose=fund[1], status="PENDING",
                                      requested_by_id=c.id, is_demo=True))
        return pr

    # Ward 06 (the demo councillor): one awaiting the Mayor, one approved and under way with a pending top-up.
    make(6, 1, "Sample community park upgrade — Sample Ward 06", "HORTICULTURE", 3_800_000, 150, 0, "PROPOSED",
         justification="No open space for children within 1 km; residents' petition with 400 signatures (demo).")
    make(6, 2, "Sample interlocking-tile lanes — Sample Ward 06 blocks C & D", "ROADS", 2_400_000, 120, 70, "APPROVED",
         sanction=2_200_000, progress=55, note="Approved with Rs 22 lakh; reuse existing kerb stones where possible (demo).",
         spend=[(650_000, "Running bill 1 - tiles and labour", 40), (980_000, "Running bill 2 - lanes C1-C6", 12)],
         fund=(450_000, "Two extra lanes added after the joint site survey; drainage slope correction needed (demo)."))
    # Other wards: a pending proposal, a returned one, and a rejected one.
    make(12, 1, "Sample solar streetlights on the canal road — Sample Ward 12", "STREETLIGHT", 1_650_000, 90, 0, "PROPOSED")
    make(25, 1, "Sample covered drain — Sample Ward 25 market lane", "WATER_SEWER", 5_200_000, 200, 0, "RETURNED",
         note="Attach the junior engineer's estimate and split it into two phases (demo).")
    make(31, 1, "Sample decorative gate — Sample Ward 31 entrance", "ROADS", 1_200_000, 60, 0, "REJECTED",
         note="Not a priority this year; resubmit after drainage works (demo).")


def seed_announcements(db: Session, users: dict) -> None:
    """Fictional city and ward updates for the Info Center. Published through the real service so citizens in the
    affected wards get them in their Notification Center, then back-dated to look like a few days of activity."""
    from app.models import Announcement, Notification
    from app.services import announcements as ann

    wards = {w.number: w for w in db.scalars(select(Ward))}
    now = _now()
    items = [
        # (hours ago, author, title, body, category, severity, ward number or None, valid for hours or None)
        (2, users["heads"]["WATER_SEWER"], "Water supply interruption for pipeline repair (DEMO)",
         "Water supply will be off from 10:00 to 16:00 tomorrow in Sample Ward 06 for a pipeline repair. Please store water in advance. "
         "Tanker requests: report through Bathinda 360. This is a fictional demo notice.", "WATER", "ADVISORY", 6, 48),
        (5, users["mayor"], "Monsoon preparedness: drains being cleaned city-wide (DEMO)",
         "Desilting of major drains is under way across the city this week. Please do not dump waste in drains, and report waterlogging "
         "with a photo in Bathinda 360. Fictional demo message from the Mayor's Office.", "WEATHER_SAFETY", "INFO", None, 24 * 10),
        (9, users["commissioner"], "Heavy rain alert: avoid low-lying underpasses (DEMO)",
         "Heavy rain is expected tonight. Avoid low-lying underpasses and keep children away from open drains. In an emergency dial 112. "
         "Fictional demo alert for demonstration only.", "WEATHER_SAFETY", "URGENT", None, 36),
        (20, users["heads"]["SANITATION"], "Changed garbage collection timing (DEMO)",
         "From Monday, door-to-door collection in Sample Ward 06 starts at 07:00 instead of 08:00. Please keep segregated wet and dry "
         "waste ready. Fictional demo notice.", "SANITATION", "INFO", 6, 24 * 14),
        (30, users["councillors"][6], "Ward meeting on park upkeep this Saturday (DEMO)",
         "Residents of Sample Ward 06 are invited to a ward meeting on park maintenance at the community hall, Saturday 11:00. "
         "Fictional demo notice.", "EVENT", "INFO", 6, 24 * 5),
        (44, users["heads"]["HEALTH"], "Free health check-up camp (DEMO)",
         "A free blood-pressure and sugar check-up camp will be held at the sample civic centre on Sunday, 09:00 to 13:00. "
         "Fictional demo notice.", "HEALTH", "INFO", None, 24 * 6),
        (60, users["heads"]["ROADS"], "Road resurfacing: traffic diversion (DEMO)",
         "Resurfacing work on the main road of Sample Ward 12 will continue for three nights. Traffic will be diverted via the service "
         "lane from 22:00 to 05:00. Fictional demo notice.", "ROADS_TRAFFIC", "ADVISORY", 12, 24 * 4),
        (90, users["heads"]["STREETLIGHT"], "LED streetlight replacement drive (DEMO)",
         "Old streetlights in Sample Wards 20 to 25 are being replaced with LED fittings this month. Report any light still not "
         "working after replacement. Fictional demo notice.", "POWER_STREETLIGHT", "INFO", None, None),
        (24 * 9, users["commissioner"], "Property survey team visiting homes (DEMO, expired)",
         "Survey staff carrying identity cards visited homes last week. This fictional notice has expired and appears only in the "
         "archive.", "GENERAL", "INFO", None, 24 * 2),
    ]
    for hours, author, title, body, cat, sev, ward_no, valid_h in items:
        when = now - timedelta(hours=hours)
        a = ann.publish(db, author, title=title, body=body, category=cat, severity=sev,
                        ward_id=wards[ward_no].id if ward_no else None,
                        valid_until=(when + timedelta(hours=valid_h)) if valid_h else None, link_url=None, is_demo=True)
        a.published_at = when
        db.flush()
        for n in db.scalars(select(Notification).where(Notification.entity_type == ann.ENTITY, Notification.entity_id == a.id)):
            n.created_at = when
            if hours > 24 * 3:
                n.status, n.read_at = ("READ", when) if n.channel == "IN_APP" else (n.status, n.read_at)
    db.flush()


def seed_waiting_confirmation(db: Session, users: dict) -> None:
    """Showcase: the demo citizen's pothole complaint, done by the officer and waiting for the citizen to confirm."""
    cats = {c.code: c for c in db.scalars(select(ComplaintCategory))}
    main = users["citizens"][0]
    now = _now()
    cat = cats["POTHOLE"]
    fo = users["field"]["ROADS"][0]
    ward = db.get(Ward, main.ward_id)
    lat, lng = _point_in(random.Random(11), ward)
    created = now - timedelta(days=1, hours=6)
    assigned = created + timedelta(seconds=12)
    started = created + timedelta(hours=5)
    done = now - timedelta(hours=3)
    c = Complaint(reference_no="B360-DEMO-CNFM1", title="Deep pothole outside Sample School gate",
                  description="A deep pothole has formed right outside the school gate. Children and two-wheelers are at risk.",
                  category_id=cat.id, department_id=cat.department_id, ward_id=ward.id, citizen_id=main.id, status=S.PENDING_APPROVAL,
                  priority="HIGH", authority="MC", latitude=lat, longitude=lng, location=from_shape(Point(lng, lat), srid=4326),
                  address_text="School Road, Sample Ward 06 (fictional)", source="B360_WEB", is_demo=True, created_at=created,
                  triaged_at=created, first_response_at=assigned, routed_automatically=True, current_assignee_id=fo.id,
                  sla_due_at=created + timedelta(hours=cat.sla_hours),
                  start_due_at=min(assigned + timedelta(hours=min(max(cat.sla_hours * 0.25, 2.0), 24.0)), created + timedelta(hours=cat.sla_hours)),
                  work_started_at=started, confirm_requested_at=done,
                  ai_suggestion={"category_code": "POTHOLE", "priority": "HIGH", "confidence": 0.88, "provider": "rules",
                                 "model": rules.RULES_VERSION, "reasons": ["Matched keywords: pothole"], "advisory": True,
                                 "summary": "Deep pothole outside Sample School gate.", "possible_duplicates": []})
    db.add(c)
    db.flush()
    db.add(ComplaintAssignment(complaint_id=c.id, assignee_id=fo.id, assigned_by_id=None, method="AUTO",
                               reason="Automatic (new complaint): on duty, covers this ward, 2 open jobs", department_id=cat.department_id,
                               due_at=c.sla_due_at, created_at=assigned))
    dept = db.get(Department, cat.department_id)
    steps = [(None, S.SUBMITTED, main, "Complaint submitted", created),
             (S.SUBMITTED, S.SUBMITTED, None, f"Routed to {dept.name} (category chosen by the citizen)", created + timedelta(seconds=1)),
             (S.SUBMITTED, S.ASSIGNED, None, f"Assigned automatically to {fo.full_name} (on duty, covers this ward, 2 open jobs)", assigned),
             (S.ASSIGNED, S.IN_PROGRESS, fo, "Work started", started),
             (S.IN_PROGRESS, S.PENDING_APPROVAL, fo, "Work completed — waiting for the citizen or ward councillor to confirm: pothole filled and compacted",
              done)]
    for frm, to, actor, note, ts in steps:
        db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=frm, to_status=to, changed_by_id=actor.id if actor else None,
                                      note=note, created_at=ts, updated_at=ts))
    photo = _demo_photo("DEMO after-work photo", "Pothole filled & compacted", "Illustration - not a real photograph")
    db.add(Attachment(entity_type="complaint", entity_id=c.id, complaint_id=c.id, kind="RESOLUTION_EVIDENCE",
                      file_name="demo-after-work.jpg", uploaded_by_id=fo.id, latitude=lat, longitude=lng, is_demo=True,
                      created_at=done - timedelta(minutes=4), **{k: photo[k] for k in ("stored_path", "mime_type", "size_bytes", "sha256")}))
    db.add(Notification(user_id=main.id, title="Is it fixed? B360-DEMO-CNFM1",
                        body="The field officer has marked the work as done and uploaded a photo. Please confirm it is fixed, or tell us it is not.",
                        link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id))


def _demo_photo(*lines: str) -> dict:
    """A generated placeholder image, visibly labelled as DEMO - never presented as a real photograph."""
    import io

    from PIL import Image, ImageDraw, ImageFont

    from app.services import storage

    img = Image.new("RGB", (960, 640), (58, 62, 70))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 420, 960, 640], fill=(92, 96, 104))          # road
    d.ellipse([340, 470, 620, 560], fill=(70, 74, 80), outline=(140, 140, 140), width=4)  # filled patch
    for i in range(0, 960, 120):
        d.rectangle([i + 20, 520, i + 80, 530], fill=(235, 235, 235))
    d.rectangle([0, 0, 960, 70], fill=(242, 106, 27))
    try:
        big, small = ImageFont.load_default(size=34), ImageFont.load_default(size=24)
    except TypeError:  # older Pillow
        big = small = ImageFont.load_default()
    d.text((24, 16), lines[0], fill=(255, 255, 255), font=big)
    for i, text in enumerate(lines[1:]):
        d.text((24, 100 + i * 40), text, fill=(255, 255, 255), font=small)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return storage.process_image(buf.getvalue(), "demo-after-work.jpg")


def seed_duty(db: Session, users: dict) -> None:
    """A few officers off duty or on leave, so availability visibly drives auto-assignment."""
    now = _now()
    for code, i, status in (("HEALTH", 1, "ON_LEAVE"), ("SANITATION", 1, "OFF_DUTY"), ("HORTICULTURE", 1, "OFF_DUTY")):
        officers = users["field"].get(code) or []
        if len(officers) > i:
            officers[i].duty_status, officers[i].duty_updated_at = status, now - timedelta(hours=6)


def run(db: Session, seed: int = 360) -> dict:
    rng = random.Random(seed)
    users = seed_users(db, rng)
    seed_duty(db, users)
    seed_showcase(db, users)
    seed_waiting_confirmation(db, users)
    seed_complaints(db, rng, users)
    seed_sanitation(db, rng, users)
    seed_infrastructure(db, rng, users)
    seed_projects(db, rng, users)
    seed_ward_proposals(db, rng, users)
    seed_announcements(db, users)
    db.flush()
    return {"complaints": db.scalar(select(func.count(Complaint.id))), "users": db.scalar(select(func.count(User.id)))}
