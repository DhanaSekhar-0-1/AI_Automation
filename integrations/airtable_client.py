"""
integrations/airtable_client.py
Compatible with pyairtable >= 3.0.0.

CONFIRMED STILL BROKEN in the uploaded version:
  1. sort=[{"field": "Time_stamp", "direction": "asc"}]  ← pyairtable v3 dict sort crash
     pyairtable v3 expects: sort=["Time_stamp"]  (plain string list)
     Crash: 'dict' object has no attribute 'startswith'

  2. Formula uses single-quotes: LOWER({Email})='email@test.com'
     Breaks on emails with apostrophes. Use double-quote syntax instead.

  3. health_check uses .all(max_records=1) — .first() is cleaner in v3.
"""

from pyairtable import Api
from loguru import logger
from config import settings


class AirtableClient:
    def __init__(self):
        self._api = Api(settings.airtable_api_key)
        self._base = self._api.base(settings.airtable_base_id)

        self.leads_table         = self._base.table(settings.airtable_leads_table)
        self.conversations_table = self._base.table(settings.airtable_conversations_table)
        self.tasks_table         = self._base.table(settings.airtable_tasks_table)

        logger.info(f"Airtable initialised | Base={settings.airtable_base_id}")

    # ── Leads ──────────────────────────────────────────────────────────────────

    def find_lead_by_email(self, email: str):
        if not email:
            return None
        try:
            safe_email = email.lower().replace('"', '')
            formula = f'LOWER({{Email}})=LOWER("{safe_email}")'
            return self.leads_table.first(formula=formula)
        except Exception as e:
            logger.error(f"find_lead_by_email error: {e}")
            return None

    def upsert_lead(self, lead):
        if not lead.email:
            raise ValueError("Lead email is required")
        try:
            existing = self.find_lead_by_email(lead.email)
            if existing:
                record_id = existing["id"]
                updated = self.leads_table.update(
                    record_id,
                    {
                        "Status":    lead.status,
                        "Notes":     lead.notes,
                        "UpdatedAt": lead.updated_at,
                    },
                )
                logger.info(f"Lead updated | id={record_id} | email={lead.email}")
                return updated

            created = self.leads_table.create(lead.to_airtable_fields())
            if "id" not in created:
                raise RuntimeError("Airtable create failed: missing record id")
            logger.info(f"Lead created | id={created['id']} | email={lead.email}")
            return created

        except Exception as e:
            logger.error(f"upsert_lead error: {e}")
            raise

    def update_lead_status(self, record_id: str, status: str):
        try:
            return self.leads_table.update(record_id, {"Status": status})
        except Exception as e:
            logger.error(f"update_lead_status error: {e}")
            raise

    # ── Conversations ──────────────────────────────────────────────────────────

    def log_conversation(self, conv):
        try:
            record = self.conversations_table.create(conv.to_airtable_fields())
            if "id" not in record:
                raise RuntimeError("Conversation insert failed")
            return record
        except Exception as e:
            logger.error(f"log_conversation error: {e}")
            raise

    def get_conversation_history(self, lead_email: str, limit: int = 5) -> list[dict]:
        """
        FIX: pyairtable v3 sort format changed from dict to string.
          BROKEN (v2):  sort=[{"field": "Time_stamp", "direction": "asc"}]
          FIXED  (v3):  sort=["Time_stamp"]   ← plain string = ascending
                        sort=["-Time_stamp"]  ← prefix "-" = descending
        """
        if not lead_email:
            return []
        try:
            safe_email = lead_email.lower().replace('"', '')
            formula = f'LOWER({{LeadEmail}})=LOWER("{safe_email}")'
            records = self.conversations_table.all(
                formula=formula,
                sort=["Time_stamp"],   # FIX: string format, not dict
                max_records=limit,
            )
            return records or []
        except Exception as e:
            logger.error(f"get_conversation_history error: {e}")
            return []

    # ── Tasks ──────────────────────────────────────────────────────────────────

    def create_task(self, task):
        try:
            record = self.tasks_table.create(task.to_airtable_fields())
            if "id" not in record:
                raise RuntimeError("Task creation failed")
            return record
        except Exception as e:
            logger.error(f"create_task error: {e}")
            raise

    # ── Health check ───────────────────────────────────────────────────────────

    def health_check(self) -> bool:
        try:
            self.leads_table.first()
            logger.info("Airtable connection OK")
            return True
        except Exception as e:
            logger.error(f"Airtable health check FAILED: {e}")
            return False


# Singleton
airtable = AirtableClient()