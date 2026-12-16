import os

# Must be set before the app/config is imported.
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://bathinda360:bathinda360@localhost:5432/bathinda360_test")
os.environ.setdefault("UPLOAD_DIR", "/tmp/b360-test-uploads")
os.environ["LLM_PROVIDER"] = "none"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.rbac import R  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import CitizenProfile, Department, Role, User, Ward  # noqa: E402
from app.seed.reference import ensure_reference_data  # noqa: E402

PASSWORD = "Test-pass-123"
_HASH = None

# A point inside DEMO ward 6 (see seed.reference.WARD_GRID)
WARD6_POINT = (30.178, 74.955)  # inside DEMO grid cell for ward 6 (row 0, column 5)


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean():
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    with SessionLocal() as db:
        ensure_reference_data(db)
        db.commit()
    yield


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client():
    return TestClient(app)


def _hash():
    global _HASH
    if _HASH is None:
        _HASH = hash_password(PASSWORD)
    return _HASH


@pytest.fixture
def users(db):
    roles = {r.code: r for r in db.scalars(select(Role))}
    depts = {d.code: d for d in db.scalars(select(Department))}
    ward = db.scalar(select(Ward).where(Ward.number == 6))
    ward7 = db.scalar(select(Ward).where(Ward.number == 7))

    def mk(key, role, dept=None, ward_id=None):
        u = User(email=f"{key}@test.example", full_name=key.replace("_", " ").title(), password_hash=_hash(), role_id=roles[role].id,
                 department_id=depts[dept].id if dept else None, ward_id=ward_id, phone="9876543210" if role == R.CITIZEN else None, is_demo=True)
        db.add(u)
        return u

    out = {
        "admin": mk("admin", R.SUPER_ADMIN),
        "mayor": mk("mayor", R.MAYOR),
        "commissioner": mk("commissioner", R.COMMISSIONER),
        "auditor": mk("auditor", R.AUDITOR),
        "head_light": mk("head_light", R.DEPARTMENT_HEAD, "STREETLIGHT"),
        "head_roads": mk("head_roads", R.DEPARTMENT_HEAD, "ROADS"),
        "fo_light": mk("fo_light", R.FIELD_OFFICER, "STREETLIGHT"),
        "fo_light2": mk("fo_light2", R.FIELD_OFFICER, "STREETLIGHT"),
        "fo_roads": mk("fo_roads", R.FIELD_OFFICER, "ROADS"),
        "citizen": mk("citizen", R.CITIZEN),
        "citizen2": mk("citizen2", R.CITIZEN),
        "councillor6": mk("councillor6", R.COUNCILLOR, ward_id=ward.id),
        "councillor7": mk("councillor7", R.COUNCILLOR, ward_id=ward7.id),
    }
    db.flush()
    for key in ("citizen", "citizen2"):
        db.add(CitizenProfile(user_id=out[key].id, ward_id=ward.id, notification_preferences={"in_app": True, "sms": key == "citizen"}))
    db.commit()
    return out


@pytest.fixture
def auth(client, users):
    cache: dict[str, dict] = {}

    def headers(key: str) -> dict:
        if key not in cache:
            r = client.post("/api/v1/auth/login", json={"email": f"{key}@test.example", "password": PASSWORD})
            assert r.status_code == 200, r.text
            cache[key] = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return cache[key]

    return headers


@pytest.fixture
def streetlight_complaint(client, auth):
    lat, lng = WARD6_POINT
    r = client.post("/api/v1/complaints", headers=auth("citizen"), json={
        "title": "Streetlight not working on park road",
        "description": "Three street lights near the park are not working for a week, the road is dark at night.",
        "latitude": lat, "longitude": lng, "address_text": "Park road (test)",
    })
    assert r.status_code == 201, r.text
    return r.json()


def jpeg_bytes(size=(640, 480), color=(120, 140, 160)) -> bytes:
    import io

    from PIL import Image, ImageDraw

    img = Image.new("RGB", size, color)
    d = ImageDraw.Draw(img)
    for i in range(0, size[0], 20):
        d.line([(i, 0), (size[0] - i, size[1])], fill=(255, 255, 255), width=3)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()
