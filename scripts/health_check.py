"""
scripts/health_check.py
Quick system health check + Gmail/Sheets OAuth setup.

Usage:
  python scripts/health_check.py
  python scripts/health_check.py --auth-gmail
"""

import asyncio
import httpx
import sys
from rich.console import Console
from rich.table import Table

# Gmail OAuth
from integrations.gmail_client import gmail

console = Console()


# ── Gmail OAuth Setup ────────────────────────────────────────────────
def run_gmail_auth():
    console.print("\n[bold]Google OAuth Setup (Gmail + Sheets)[/bold]\n")
    try:
        gmail._get_service()  # triggers OAuth flow
        console.print("[green]✅ Authentication successful — token.json created[/green]\n")
    except Exception as e:
        console.print(f"[red]❌ Auth failed: {e}[/red]\n")


# ── Health Checks ────────────────────────────────────────────────────
async def check_pipeline():
    results = []

    # Ollama
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get("http://localhost:11434/api/tags")
            models = [m["name"] for m in r.json().get("models", [])]
            has_model = len(models) > 0
            results.append(("Ollama", "✓ Running" if has_model else "⚠ No models", has_model))
    except Exception:
        results.append(("Ollama", "✗ Not reachable", False))

    # Pipeline server
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get("http://localhost:8000/health")
            d = r.json()
            results.append(("Pipeline (FastAPI)", "✓ Running", True))
            results.append(("Airtable", "✓ Connected" if d.get("airtable") else "✗ Not connected", d.get("airtable", False)))
    except Exception:
        results.append(("Pipeline (FastAPI)", "✗ Not running", False))
        results.append(("Airtable", "? (pipeline not running)", False))

    # N8N
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            await c.get("http://localhost:5678")
            results.append(("N8N", "✓ Running", True))
    except Exception:
        results.append(("N8N", "✗ Not running", False))

    # Gradio UI
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            await c.get("http://localhost:7860")
            results.append(("Gradio UI", "✓ Running", True))
    except Exception:
        results.append(("Gradio UI", "○ Not running", None))

    return results


# ── Main ─────────────────────────────────────────────────────────────
async def main():
    console.print("\n[bold]BookLeaf AI — System Health Check[/bold]\n")
    results = await check_pipeline()

    table = Table(show_header=True, header_style="bold")
    table.add_column("Component", style="dim", width=22)
    table.add_column("Status")

    for name, status, ok in results:
        color = "green" if ok is True else ("yellow" if ok is None else "red")
        table.add_row(name, f"[{color}]{status}[/{color}]")

    console.print(table)

    all_ok = all(ok is not False for _, _, ok in results)
    if all_ok:
        console.print("\n[green]All systems go — ready for demo![/green]\n")
    else:
        console.print("\n[yellow]Some services need attention.[/yellow]\n")


# ── Entry Point ──────────────────────────────────────────────────────
if __name__ == "__main__":
    if "--auth-gmail" in sys.argv:
        run_gmail_auth()
    else:
        asyncio.run(main())