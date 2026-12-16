"""Integration adapters.

An adapter turns an external source into a stream of normalised ``ExternalComplaint`` records. Only the CSV and
webhook adapters are functional today. Adapters for existing government portals are **mock** adapters: they return
clearly-labelled synthetic records so the import/deduplication pipeline can be demonstrated, and they never claim a
live connection. Replacing a mock with a real adapter requires written authorisation and documented API access.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta, timezone

from app.core.config import get_settings


@dataclass
class ExternalComplaint:
    external_id: str
    title: str
    description: str
    category_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    address_text: str | None = None
    reported_at: datetime | None = None
    extra: dict = field(default_factory=dict)

    def checksum(self) -> str:
        d = asdict(self)
        d["reported_at"] = self.reported_at.isoformat() if self.reported_at else None
        return hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()


@dataclass
class ConnectionResult:
    ok: bool
    status: str  # MOCK | NOT_CONNECTED | CONFIGURED | ERROR
    message: str


class AdapterError(Exception):
    pass


class BaseAdapter:
    simulated = False

    def __init__(self, source):
        self.source = source

    def test_connection(self) -> ConnectionResult:  # pragma: no cover - overridden
        raise NotImplementedError

    def fetch(self, since: datetime | None = None) -> list[ExternalComplaint]:
        raise AdapterError(f"{self.source.name} does not support pull synchronisation")


class MockPortalAdapter(BaseAdapter):
    """Synthetic records standing in for an authorised feed from an existing portal. Always labelled as simulated."""

    simulated = True
    SAMPLES = [
        ("Streetlight not working near community centre", "Streetlight pole light off for three nights.", "STREETLIGHT_FAULT", 30.2085, 74.9412),
        ("Garbage not collected in lane", "Door to door garbage vehicle did not come for two days.", "GARBAGE_NOT_COLLECTED", 30.1932, 74.9268),
        ("Sewer overflowing on main road", "Sewer water overflowing near the market.", "SEWER_OVERFLOW", 30.2214, 74.9566),
        ("Pothole near school gate", "Deep pothole causing accidents near school.", "POTHOLE", 30.2047, 74.9619),
        ("Water supply disrupted", "No water supply since morning in the block.", "WATER_SUPPLY", 30.2301, 74.9342),
    ]

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(True, "MOCK", "Mock adapter — no connection to the real portal exists. Records produced are simulated DEMO data.")

    def fetch(self, since: datetime | None = None) -> list[ExternalComplaint]:
        if not get_settings().demo_mode:
            raise AdapterError("Mock adapters are disabled when DEMO_MODE is off")
        base = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        prefix = self.source.code.upper().replace("_", "-")
        return [
            ExternalComplaint(external_id=f"{prefix}-SIM-{i + 1:04d}", title=f"{t} (simulated import)", description=f"{d} [Simulated record from mock adapter — not real portal data]",
                              category_code=c, latitude=lat, longitude=lng, reported_at=base - timedelta(hours=6 * (i + 1)), extra={"simulated": True})
            for i, (t, d, c, lat, lng) in enumerate(self.SAMPLES)
        ]


class ManualAdapter(BaseAdapter):
    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(False, "NOT_CONNECTED", "Manual source — information is linked or entered by staff. No automated connection.")


class CsvAdapter(BaseAdapter):
    REQUIRED = ("external_id", "title", "description")
    COLUMNS = ("external_id", "title", "description", "category_code", "latitude", "longitude", "address_text", "reported_at")
    MAX_ROWS = 5000

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(True, "CONFIGURED", "CSV upload is available. Use the template; rows are deduplicated on external_id.")

    @classmethod
    def parse(cls, raw: bytes) -> tuple[list[ExternalComplaint], list[dict]]:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise AdapterError("CSV must be UTF-8 encoded") from e
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames or any(c not in reader.fieldnames for c in cls.REQUIRED):
            raise AdapterError(f"CSV must include columns: {', '.join(cls.REQUIRED)}")
        records, errors = [], []
        for n, row in enumerate(reader, start=2):
            if n - 1 > cls.MAX_ROWS:
                errors.append({"row": n, "error": f"Row limit of {cls.MAX_ROWS} exceeded; remaining rows ignored"})
                break
            try:
                records.append(cls.row_to_record(row))
            except (ValueError, KeyError) as e:
                errors.append({"row": n, "external_id": (row.get("external_id") or "")[:120], "error": str(e)})
        return records, errors

    @staticmethod
    def row_to_record(row: dict) -> ExternalComplaint:
        def clean(k, limit):
            v = (row.get(k) or "").strip()
            return v[:limit] if v else None

        ext, title, desc = clean("external_id", 120), clean("title", 200), clean("description", 4000)
        if not ext:
            raise ValueError("external_id is required")
        if not title or len(title) < 5:
            raise ValueError("title must be at least 5 characters")
        if not desc or len(desc) < 10:
            raise ValueError("description must be at least 10 characters")
        lat = float(row["latitude"]) if (row.get("latitude") or "").strip() else None
        lng = float(row["longitude"]) if (row.get("longitude") or "").strip() else None
        if (lat is None) != (lng is None):
            raise ValueError("latitude and longitude must be given together")
        reported = None
        if (row.get("reported_at") or "").strip():
            reported = datetime.fromisoformat(row["reported_at"].strip())
            if reported.tzinfo is None:
                reported = reported.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
        cat = clean("category_code", 60)
        return ExternalComplaint(external_id=ext, title=title, description=desc, category_code=cat.upper() if cat else None,
                                 latitude=lat, longitude=lng, address_text=clean("address_text", 255), reported_at=reported)


class WebhookAdapter(BaseAdapter):
    SIGNATURE_HEADER = "X-B360-Signature"

    def secret(self) -> str | None:
        import os

        return os.environ.get(self.source.secret_env_var or "") or None

    def test_connection(self) -> ConnectionResult:
        if not self.secret():
            return ConnectionResult(False, "NOT_CONNECTED", f"Set {self.source.secret_env_var} to enable signed inbound webhooks. No partner is connected.")
        return ConnectionResult(True, "CONFIGURED", "Webhook secret configured. Awaiting signed requests from an authorised partner.")

    def verify(self, body: bytes, signature: str | None) -> bool:
        secret = self.secret()
        if not secret or not signature:
            return False
        expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip())


def adapter_for(source) -> BaseAdapter:
    return {"MOCK": MockPortalAdapter, "CSV": CsvAdapter, "WEBHOOK": WebhookAdapter, "MANUAL": ManualAdapter}.get(source.adapter_type, ManualAdapter)(source)
