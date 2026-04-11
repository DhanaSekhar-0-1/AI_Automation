"""
database/schema.py
Python dataclasses that mirror the Airtable table schema.
Used for type-safe record creation across the codebase.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal


LeadStatus   = Literal["New", "Contacted", "Qualified", "Escalated", "Closed"]
LeadSource   = Literal["Webhook", "Gmail", "Manual", "Form", "WhatsApp"]
IntentType   = Literal["FAQ", "LeadQualify", "Escalate", "Unknown"]
TaskPriority = Literal["Low", "Medium", "High", "Urgent"]
TaskStatus   = Literal["Todo", "In Progress", "Done"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Lead:
    name: str
    email: str
    phone: str = ""
    status: LeadStatus = "New"
    source: LeadSource = "Webhook"
    notes: str = ""
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)

    def to_airtable_fields(self) -> dict:
        return {
            "Name":      self.name,
            "Email":     self.email,
            "Phone":     self.phone,
            "Status":    self.status,
            "Source":    self.source,
            "Notes":     self.notes,
            "CreatedAt": self.created_at,
            "UpdatedAt": self.updated_at,
        }


@dataclass
class Conversation:
    lead_id: str
    lead_email: str
    user_message: str
    ai_response: str
    intent: IntentType = "Unknown"
    model_used: str = ""
    latency_ms: int = 0
    flagged_for_review: bool = False
    timestamp: str = field(default_factory=_now_iso)

    def to_airtable_fields(self) -> dict:
        return {
            "LeadID":           [self.lead_id] if self.lead_id else [],
            "LeadEmail":        self.lead_email,
            "UserMessage":      self.user_message,
            "AIResponse":       self.ai_response,
            "Intent":           self.intent,
            "ModelUsed":        self.model_used,
            "LatencyMs":        self.latency_ms,
            "FlaggedForReview": self.flagged_for_review,
            "Time_stamp":        self.timestamp,
        }


@dataclass
class Task:
    title: str
    owner: str = ""
    due_date: str = ""
    priority: TaskPriority = "Medium"
    status: TaskStatus = "Todo"
    related_lead: str = ""

    def to_airtable_fields(self) -> dict:
        return {
            "Title":       self.title,
            "Owner":       self.owner,
            "DueDate":     self.due_date,
            "Priority":    self.priority,
            "Status":      self.status,
            "RelatedLead": self.related_lead,
        }
