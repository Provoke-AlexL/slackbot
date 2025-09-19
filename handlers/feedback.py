# slackbot/handlers/feedback.py
import os
import re
import json
import requests
from fastmcp import Client
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from utils.state import get_last_email_id, put_pending_feedback

CONFIG = {
    "mcpServers": {
        "copy": {
            "url": os.environ["MCP_SERVER_URL"]
        }
    }
}
SLACK = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
EMAIL_URL_RE = re.compile(
    r"https?://app\.hubspot\.com/email/\d+/edit/(\d+)(?:/content)?")


def _ensure_email_link(text: str, channel_id: str) -> str | None:
    m = EMAIL_URL_RE.search(text)
    if m:
        portal = os.environ.get("HUBSPOT_PORTAL_ID", "")
        return f"https://app.hubspot.com/email/{portal}/edit/{m.group(1)}/content"
    last_id = get_last_email_id(channel_id)
    if last_id:
        portal = os.environ.get("HUBSPOT_PORTAL_ID", "")
        return f"https://app.hubspot.com/email/{portal}/edit/{last_id}/content"
    return None


async def handle_feedback(text: str, user_id: str, channel_id: str, response_url: str):
    email_url = _ensure_email_link(text, channel_id)
    if not email_url:
        requests.post(response_url, json={"response_type": "ephemeral",
                                          "text": "❗ Please include a HubSpot email URL, or create a draft first so I can use the most recent id."})
        return

    # Guarantee a URL appears in the command the MCP sees
    if email_url not in text:
        text = f"{text.strip()} {email_url}"

    client = Client(CONFIG)
    async with client:
        # PREVIEW ONLY
        result = await client.call_tool("email_feedback_update", {"command": text, "apply": False})

    try:
        data = result.data if isinstance(
            result.data, dict) else json.loads(result.data or "{}")
    except Exception:
        data = {"ok": False, "detail": str(result.data)}

    if not data.get("ok"):
        requests.post(response_url, json={"response_type": "ephemeral",
                                          "text": f"⚠️ Couldn’t prepare the update. Details: {data}"})
        return

    email_id = data.get("emailId")
    subj = data.get("subject") or "(subject unchanged)"
    pre = data.get("preview_text") or "—"
    body_preview = (data.get("preview_html") or "").strip()
    # strip tags for compact preview
    body_preview_txt = re.sub(r"<[^>]+>", "", body_preview)
    if len(body_preview_txt) > 900:
        body_preview_txt = body_preview_txt[:899].rstrip() + "…"

    blocks = [
        {"type": "section", "text": {"type": "mrkdwn",
                                     "text": f"*Proposed update for email* `{email_id}`"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Subject:*\n{subj}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Preheader:*\n{pre}"}},
        {"type": "section", "text": {"type": "mrkdwn",
                                     "text": f"*Body preview:*\n```{body_preview_txt}```"}},
        {"type": "context", "elements": [
            {"type": "mrkdwn", "text": "React with :white_check_mark: to apply, or :x: to discard."}]},
    ]
    msg = SLACK.chat_postMessage(
        channel=channel_id, text="Feedback preview", blocks=blocks)
    ts = msg["ts"]

    # save command so a reaction can apply it
    put_pending_feedback(
        channel_id, ts, {"command": text, "emailId": email_id})

    try:
        SLACK.reactions_add(channel=channel_id, timestamp=ts,
                            name="white_check_mark")
        SLACK.reactions_add(channel=channel_id, timestamp=ts, name="x")
    except SlackApiError:
        pass

    # ephemeral ack
    requests.post(response_url, json={"response_type": "ephemeral",
                  "text": "👀 Preview posted. Approve with ✅ or discard with ❌."})
