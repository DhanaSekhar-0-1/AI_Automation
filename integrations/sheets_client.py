"""
integrations/sheets_client.py
Syncs Airtable Leads data to Google Sheets for non-technical stakeholders.
Uses the same OAuth2 credentials as Gmail.
"""

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from loguru import logger
import os

from config import settings

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

LEADS_SHEET_NAME  = "Leads"
LEADS_HEADER_ROW  = [
    "Name", "Email", "Phone", "Status", "Source", "Notes", "CreatedAt"
]


class SheetsClient:
    def __init__(self):
        self._service = None

    def _get_service(self):
        if self._service:
            return self._service

        creds = None
        token_path = settings.gmail_token_path   # reuse same token

        if os.path.exists(token_path):
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)

        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())

        self._service = build("sheets", "v4", credentials=creds)
        return self._service

    def ensure_header(self) -> None:
        """Write header row if the sheet is empty."""
        try:
            service = self._get_service()
            result = service.spreadsheets().values().get(
                spreadsheetId=settings.sheets_spreadsheet_id,
                range=f"{LEADS_SHEET_NAME}!A1:G1",
            ).execute()

            if not result.get("values"):
                service.spreadsheets().values().update(
                    spreadsheetId=settings.sheets_spreadsheet_id,
                    range=f"{LEADS_SHEET_NAME}!A1",
                    valueInputOption="RAW",
                    body={"values": [LEADS_HEADER_ROW]},
                ).execute()
                logger.info("Sheets header row written.")
        except Exception as exc:
            logger.error(f"Sheets ensure_header failed: {exc}")

    def append_lead(self, lead_fields: dict) -> bool:
        """
        Appends one lead row to Google Sheets.
        lead_fields should be an Airtable-style fields dict.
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
                range=f"{LEADS_SHEET_NAME}!A1",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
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
