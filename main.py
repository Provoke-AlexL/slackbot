# fmt: off
import os
import sys
SRC_DIR = os.path.join(os.getcwd(), "slackbot")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from fastapi import FastAPI, Request, Form
from html import escape
import asyncio
from handlers.feedback import handle_feedback
from handlers.hubspot_copy import process_copygen
from handlers.reactions import handle_reaction


app = FastAPI()


@app.post("/slack/events")
async def slack_events(req: Request):
    body = await req.json()

    # Slack URL verification
    if body.get("type") == "url_verification":
        return {"challenge": body["challenge"]}

    # Basic event dispatch (no signature check for now)
    event = body.get("event") or {}
    if event.get("type") == "reaction_added":
        # Fire and forget; don’t make Slack wait
        asyncio.create_task(handle_reaction(event))
        print(event)

    return {"ok": True}


@app.post("/slack/copygen")
async def handle_copygen(
    text: str = Form(...),
    user_id: str = Form(...),
    channel_id: str = Form(...),
    response_url: str = Form(...)
):
    # Don't parse here — do it later
    asyncio.create_task(process_copygen(
        text, user_id, channel_id, response_url))

    return {
        "response_type": "ephemeral",
        "text": "🛠️ Generating your copy..."
    }


@app.post("/slack/feedback")
async def feedback_endpoint(
    text: str = Form(...),
    user_id: str = Form(...),
    channel_id: str = Form(...),
    response_url: str = Form(...)
):
    asyncio.create_task(handle_feedback(
        text, user_id, channel_id, response_url))
    return {"response_type": "ephemeral", "text": "✍️ Saving your feedback..."}



