"""Background worker: periodically applies SLA escalation rules and auto-closes resolved complaints."""

import logging
import time

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.escalation import run_escalations

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("bathinda360.worker")


def main() -> None:
    interval = get_settings().escalation_interval_seconds
    log.info("Escalation worker started (interval %ss)", interval)
    while True:
        try:
            with SessionLocal() as db:
                result = run_escalations(db)
                db.commit()
                log.info("Escalation run: %s", result)
            with SessionLocal() as db:
                # Monthly WhatsApp ward reports to councillors (once per month; recorded in system_settings).
                from app.services.whatsapp_bot import send_monthly_ward_reports
                reports = send_monthly_ward_reports(db)
                db.commit()
                if reports.get("sent"):
                    log.info("WhatsApp ward reports: %s", reports)
            with SessionLocal() as db:
                # Keep built-in knowledge sources (city updates, deadlines, departments) current for the AI assistants.
                from app.rag.index import sync_system_sources
                synced = sync_system_sources(db)
                db.commit()
                if synced.get("created") or synced.get("updated"):
                    log.info("Knowledge base sync: %s", synced)
        except Exception:  # noqa: BLE001 — keep the worker alive; error is logged
            log.exception("Escalation run failed")
        time.sleep(interval)


if __name__ == "__main__":
    main()
