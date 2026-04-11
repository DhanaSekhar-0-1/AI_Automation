"""
ui/app.py
Gradio chat interface for testing the pipeline locally.

Run:
  python ui/app.py
  Open http://localhost:7860 — FastAPI must be running first.

GRADIO 6.0 BREAKING CHANGES FIXED:
  1. theme= parameter moved from gr.Blocks() → launch()
     Gradio 6.0 raises UserWarning and ignores theme in Blocks constructor.

  2. gr.Chatbot(type="tuples") → REMOVED in Gradio 6.0
     Gradio 6.0 dropped the tuple format entirely. Chatbot now only accepts
     the messages format (list of dicts).

  3. History format changed completely:
     OLD (Gradio 4.x tuples):
       history.append((user_msg, bot_msg))

     NEW (Gradio 6.0 messages):
       history.append({"role": "user",      "content": user_msg})
       history.append({"role": "assistant", "content": bot_msg})

  All history.append() calls — including error messages — updated to this format.
"""

import httpx
import gradio as gr
from loguru import logger

WEBHOOK_URL        = "http://localhost:8000/webhook/incoming"
DEFAULT_NAME       = "Test User"
DEFAULT_EMAIL      = "test@example.com"
UI_TIMEOUT_SECONDS = 120   # phi3/mistral on CPU: 35-90s typical, give headroom


def chat(
    message: str,
    history: list,
    name: str,
    email: str,
) -> tuple[list, str]:
    """
    Synchronous httpx.Client — no asyncio conflict with Gradio 6.0 event loop.

    history is list[dict] in Gradio 6.0 messages format:
      [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
    """
    if not message.strip():
        return history, ""

    payload = {
        "name":    name.strip()  or DEFAULT_NAME,
        "email":   email.strip() or DEFAULT_EMAIL,
        "message": message.strip(),
        "source":  "Form",
    }

    # Always add user message first so it appears even if the request fails
    history.append({"role": "user", "content": message.strip()})

    try:
        with httpx.Client(timeout=UI_TIMEOUT_SECONDS) as client:
            resp = client.post(WEBHOOK_URL, json=payload)
            resp.raise_for_status()
            data = resp.json()

        intent     = data.get("intent",     "Unknown")
        response   = data.get("response",   "No response received.")
        latency_ms = data.get("latency_ms", 0)

        latency_str = f"{latency_ms / 1000:.1f}s" if latency_ms >= 1000 else f"{latency_ms}ms"
        badge       = f"\n\n`[intent: {intent} | {latency_str}]`"

        history.append({"role": "assistant", "content": response + badge})

    except httpx.ConnectError:
        history.append({
            "role": "assistant",
            "content": (
                "⚠️ Cannot reach the pipeline server.\n\n"
                "Start it in a separate terminal:\n"
                "```\nuvicorn workflows.intake_pipeline:app --reload\n```"
            ),
        })

    except httpx.TimeoutException:
        history.append({
            "role": "assistant",
            "content": (
                f"⚠️ Request timed out after {UI_TIMEOUT_SECONDS}s.\n\n"
                "The model is still generating. Try:\n"
                "- Wait 30s and send again (model may still be loading into RAM)\n"
                "- Check the pipeline terminal for progress logs"
            ),
        })

    except httpx.HTTPStatusError as exc:
        history.append({
            "role": "assistant",
            "content": f"⚠️ Server error {exc.response.status_code}\n\n`{exc.response.text[:300]}`",
        })

    except Exception as exc:
        logger.error(f"UI unexpected error: {exc}")
        history.append({
            "role": "assistant",
            "content": f"⚠️ Unexpected error: {exc}",
        })

    return history, ""


def build_ui() -> gr.Blocks:
    # Gradio 6.0: theme= removed from gr.Blocks() → passed to launch() instead
    with gr.Blocks(title="BookLeaf AI Automation — Test UI") as demo:

        gr.Markdown(
            "## 📚 BookLeaf AI Automation\n"
            "Test the lead intake pipeline. "
            "Messages go to the FastAPI webhook → LLM via Ollama.\n\n"
            "> ⏳ **First response may take 30-60s** while the model loads. "
            "Subsequent messages are faster."
        )

        with gr.Row():
            with gr.Column(scale=1):
                name_box = gr.Textbox(
                    label="Your Name",
                    value=DEFAULT_NAME,
                    placeholder="Full name",
                )
                email_box = gr.Textbox(
                    label="Your Email",
                    value=DEFAULT_EMAIL,
                    placeholder="email@example.com",
                )
                gr.Markdown("---")
                gr.Markdown(
                    "**Quick test messages:**\n"
                    "- How much does publishing cost?\n"
                    "- I have a manuscript ready to publish\n"
                    "- I want to speak to a manager\n"
                    "- What is the turnaround time?"
                )
                gr.Markdown(
                    "---\n**Intent routing:**\n"
                    "- `FAQ` → instant keyword answer\n"
                    "- `LeadQualify` → LLM asks a question\n"
                    "- `Escalate` → Slack alert + holding message"
                )

            with gr.Column(scale=3):
                # Gradio 6.0: type="tuples" removed — messages format is the only format
                chatbot = gr.Chatbot(
                    label="Conversation",
                    height=460,
                )
                with gr.Row():
                    msg_box = gr.Textbox(
                        label="",
                        placeholder="Type your message and press Enter… (first response ~30-60s)",
                        scale=5,
                        container=False,
                    )
                    send_btn = gr.Button("Send", variant="primary", scale=1)

        send_btn.click(
            fn=chat,
            inputs=[msg_box, chatbot, name_box, email_box],
            outputs=[chatbot, msg_box],
        )
        msg_box.submit(
            fn=chat,
            inputs=[msg_box, chatbot, name_box, email_box],
            outputs=[chatbot, msg_box],
        )

    return demo


if __name__ == "__main__":
    # Gradio 6.0: theme= moved here from gr.Blocks()
    build_ui().launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
    )