# BookLeaf AI Automation — Handover Guide

For non-technical stakeholders. No coding knowledge required.

## What this system does

When someone contacts BookLeaf (via the website form, Gmail, or WhatsApp):
1. Their details are automatically saved in Airtable under **Leads**
2. An AI reads their message and decides what kind of help they need
3. The AI sends an instant, context-aware reply
4. The conversation is logged in Airtable under **Conversations**
5. If urgent, the team is notified on Slack and a **Task** is created

## Where to see the data

- **Leads table** — all contacts captured by the system
- **Conversations table** — every message exchanged with the AI
- **Tasks table** — escalations that need a human response

## Understanding the Status column (Leads)

| Status | Meaning |
|--------|---------|
| New | Just captured, AI hasn't responded yet |
| Contacted | AI has engaged, lead is in conversation |
| Qualified | Lead has shared publishing intent |
| Escalated | Needs human follow-up (check Tasks table) |
| Closed | Resolved |

## How to change a lead status manually

Open Airtable → Leads → click the Status cell → pick a new value. The system respects manual changes.

## What to do when you see an Escalation

1. Check **Tasks** table — a task with priority "High" is created
2. Open the linked **Conversations** record to read the full context
3. Reply to the lead's email directly within 2 hours
4. Mark the Task status as "Done" when resolved

## How to add a new FAQ answer

Open `ai/prompt_templates.py` and add a new entry to the `FAQ_RESPONSES` dictionary:
```python
"your_keyword": "Your answer text here.",
```
No restart needed if the server is running in development mode.

## Checking system health

Ask your developer to run:
```
python scripts/health_check.py
```
This shows whether Ollama, Airtable, and the server are all working.
