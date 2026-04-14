"""
integrations/gmail_client.py
Send emails via Gmail API (OAuth2, free).
Also includes a trigger to poll for new incoming emails.

Setup once:
  1. Go to Google Cloud Console → Enable Gmail API
  2. Create OAuth2 credentials → download as credentials.json
  3. Run: python scripts/health_check.py --auth-gmail
     (opens browser, saves token.json automatically)
"""

import base64
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from loguru import logger

from config import settings

SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/spreadsheets",
]


class GmailClient:
    def __init__(self):
        self._service = None

    def _get_service(self):
        if self._service:
            return self._service

        creds = None
        token_path = settings.gmail_token_path
        creds_path = settings.gmail_credentials_path

        if os.path.exists(token_path):
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(creds_path):
                    logger.error(
                        f"credentials.json not found at {creds_path}. "
                        "Download from Google Cloud Console first."
                    )
                    raise FileNotFoundError(f"Missing {creds_path}")
                flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
                creds = flow.run_local_server(port=0)

            with open(token_path, "w") as f:
                f.write(creds.to_json())

        self._service = build("gmail", "v1", credentials=creds)
        return self._service

    def send_email(
        self,
        to: str,
        subject: str,
        body_text: str,
        body_html: str = "",
    ) -> bool:
        """Sends an email. Returns True on success."""
        try:
            service = self._get_service()
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"]    = settings.gmail_sender_address
            msg["To"]      = to

            msg.attach(MIMEText(body_text, "plain"))
            if body_html:
                msg.attach(MIMEText(body_html, "html"))

            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
            service.users().messages().send(
                userId="me", body={"raw": raw}
            ).execute()

            logger.info(f"Email sent to {to} | subject='{subject}'")
            return True

        except Exception as exc:
            logger.error(f"Gmail send failed: {exc}")
            return False

    def send_escalation_alert(self, lead_name: str, lead_email: str, message: str) -> bool:
        """Pre-formatted escalation email to the team."""
        subject = f"[BookLeaf] Escalation — {lead_name}"
        body = (
            f"A lead requires human follow-up.\n\n"
            f"Name:    {lead_name}\n"
            f"Email:   {lead_email}\n"
            f"Message: {message}\n\n"
            f"Please respond within 2 hours."
        )
        return self.send_email(
            to=settings.gmail_sender_address,
            subject=subject,
            body_text=body,
        )

    def get_unread_messages(self, max_results: int = 10) -> list[dict]:
        """
        Fetches unread messages from the inbox.
        Returns list of dicts with: id, subject, from, body_snippet.
        """
        try:
            service = self._get_service()
            result = service.users().messages().list(
                userId="me",
                q="is:unread in:inbox",
                maxResults=max_results,
            ).execute()

            messages = result.get("messages", [])
            parsed = []
            for msg_ref in messages:
                full = service.users().messages().get(
                    userId="me", id=msg_ref["id"], format="metadata",
                    metadataHeaders=["Subject", "From"]
                ).execute()

                headers = {
                    h["name"]: h["value"]
                    for h in full.get("payload", {}).get("headers", [])
                }
                parsed.append({
                    "id":      msg_ref["id"],
                    "subject": headers.get("Subject", "(no subject)"),
                    "from":    headers.get("From", ""),
                    "snippet": full.get("snippet", ""),
                })
            return parsed

        except Exception as exc:
            logger.error(f"Gmail fetch failed: {exc}")
            return []

    def mark_as_read(self, message_id: str) -> bool:
        try:
            self._get_service().users().messages().modify(
                userId="me",
                id=message_id,
                body={"removeLabelIds": ["UNREAD"]},
            ).execute()
            return True
        except Exception as exc:
            logger.error(f"Gmail mark-as-read failed: {exc}")
            return False

    def health_check(self) -> bool:
        try:
            self._get_service()
            return True
        except Exception:
            return False


gmail = GmailClient()
