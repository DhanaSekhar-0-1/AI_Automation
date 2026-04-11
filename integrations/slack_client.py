"""
integrations/slack_client.py
Posts notifications to a Slack channel via Incoming Webhook (free).
No Slack SDK needed — plain HTTP POST.
"""

import httpx
from loguru import logger

from config import settings


class SlackClient:
    def __init__(self):
        self.webhook_url = settings.slack_webhook_url

    async def notify(
        self,
        title: str,
        body: str,
        urgency: str = "normal",   # "normal" | "high"
    ) -> bool:
        """
        Sends a formatted message to the configured Slack channel.
        Returns True on success.
        """
        if not self.webhook_url:
            logger.warning("SLACK_WEBHOOK_URL not set — skipping Slack notification")
            return False

        emoji = "🚨" if urgency == "high" else "📬"
        payload = {
            "text": f"{emoji} *{title}*\n{body}",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"{emoji} *{title}*\n{body}",
                    },
                }
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self.webhook_url, json=payload)
                if resp.text == "ok":
                    logger.info(f"Slack notification sent: {title}")
                    return True
                else:
                    logger.warning(f"Slack responded with: {resp.text}")
                    return False
        except Exception as exc:
            logger.error(f"Slack notification failed: {exc}")
            return False

    async def notify_escalation(self, lead_name: str, lead_email: str, message: str) -> bool:
        return await self.notify(
            title=f"Escalation Required — {lead_name}",
            body=f"*Email:* {lead_email}\n*Message:* {message}\n*Action needed:* Human follow-up",
            urgency="high",
        )

    async def notify_new_lead(self, lead_name: str, lead_email: str, source: str) -> bool:
        return await self.notify(
            title="New Lead Captured",
            body=f"*Name:* {lead_name}\n*Email:* {lead_email}\n*Source:* {source}",
        )


slack = SlackClient()
