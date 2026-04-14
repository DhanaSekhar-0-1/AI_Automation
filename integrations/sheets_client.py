"""
integrations/sheets_client.py
Syncs Airtable Leads data to Google Sheets for non-technical stakeholders.
Uses the same OAuth2 credentials as Gmail.

FIXES:
  - BUG: insertDataOption="INSERT_ROWS" was inserting each data row ABOVE
    the header row, causing every column to show "Name" (the header).
    FIX: append to range "A2" onward so data always goes below the header.
  - ensure_header now force-writes header on every startup if row 1 is wrong.
"""

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from loguru import logger
import os

from config import settings

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

LEADS_SHEET_NAME = "Leads"
LEADS_HEADER_ROW = [
    "Name", "Email", "Phone", "Status", "Source", "Notes", "CreatedAt"
]


class SheetsClient:
    def __init__(self):
        self._service = None

    def _get_service(self):
        if self._service:
            return self._service

        creds = None
        token_path = settings.gmail_token_path

        if os.path.exists(token_path):
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)

        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())

        self._service = build("sheets", "v4", credentials=creds)
        return self._service

    def ensure_header(self) -> None:
        """
        Always write the correct header to row 1.
        FIX: previously only wrote header if sheet was empty — but after the
        INSERT_ROWS bug, row 1 was already filled with data rows, not headers.
        Now always overwrites row 1 with the correct header.
        """
        if not settings.sheets_spreadsheet_id:
            return
        try:
            service = self._get_service()
            service.spreadsheets().values().update(
                spreadsheetId=settings.sheets_spreadsheet_id,
                range=f"{LEADS_SHEET_NAME}!A1:G1",
                valueInputOption="RAW",
                body={"values": [LEADS_HEADER_ROW]},
            ).execute()
            logger.info("Sheets header row ensured.")
        except Exception as exc:
            logger.error(f"Sheets ensure_header failed: {exc}")

    def append_lead(self, lead_fields: dict) -> bool:
        """
        Appends one lead row to Google Sheets below the header.

        FIX: Previously used range="A1" with insertDataOption="INSERT_ROWS"
        which inserts ABOVE existing content — so every new row pushed the
        header down and became the new row 1, making all columns show "Name".

        FIX: Now appends to range "A2" so the API always appends after the
        last row of data, never touching row 1 (the header).
        """
        if not settings.sheets_spreadsheet_id:
            logger.warning("SHEETS_SPREADSHEET_ID not set — skipping Sheets sync")
            return False

        try:
            row = [
                lead_fields.get("Name", ""),
                lead_fields.get("Email", ""),
                lead_fields.get("Phone", ""),
                lead_fields.get("Status", ""),
                lead_fields.get("Source", ""),
                lead_fields.get("Notes", ""),
                lead_fields.get("CreatedAt", ""),
            ]
            self._get_service().spreadsheets().values().append(
                spreadsheetId=settings.sheets_spreadsheet_id,
                range=f"{LEADS_SHEET_NAME}!A2",   # FIX: was A1 → caused header overwrite
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",    # now safe — always appends after last row
                body={"values": [row]},
            ).execute()
            logger.info(f"Lead synced to Sheets: {lead_fields.get('Email', '')}")
            return True

        except Exception as exc:
            logger.error(f"Sheets append failed: {exc}")
            return False

    def health_check(self) -> bool:
        if not settings.sheets_spreadsheet_id:
            return False
        try:
            self._get_service().spreadsheets().get(
                spreadsheetId=settings.sheets_spreadsheet_id
            ).execute()
            return True
        except Exception:
            return False


sheets = SheetsClient()