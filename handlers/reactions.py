# slackbot/handlers/reactions.py
import logging
import os
import json
from fastmcp import Client
from slack_sdk import WebClient
from utils.state import pop_pending_feedback

SLACK = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
CONFIG = {
    "mcpServers": {
        "copy": {
            "url": os.environ["MCP_SERVER_URL"]
        }
    }
}

logger = logging.getLogger("reactions")
logger.setLevel(logging.INFO)


async def handle_reaction(event: dict):
    logger.info(f"reaction_added payload: {json.dumps(event)}")
    reaction = event.get("reaction")
    item = event.get("item") or {}
    channel_id = item.get("channel")
    ts = item.get("ts")
    logger.info(f"Looking up pending_feedback for key {channel_id}:{ts}")

    if not (reaction and channel_id and ts):
        logger.info("Missing reaction/channel/ts on event; ignoring.")
        return

    info = pop_pending_feedback(channel_id, ts)
    if not info:
        logger.info("No pending_feedback found for this message; ignoring.")
        return
    reaction = event.get("reaction")
    item = event.get("item") or {}
    channel_id = item.get("channel")
    ts = item.get("ts")
    if not (reaction and channel_id and ts):
        return

    if reaction == "white_check_mark":
        info = pop_pending_feedback(channel_id, ts)   # <-- move here
        if not info:
            return
        client = Client(CONFIG)
        async with client:
            logger.info(
                f"Applying MCP feedback update with command: {info.get('command')[:200]}...")

            result = await client.call_tool("email_feedback_update",
                                            {"command": info["command"], "apply": True})
        try:
            data = result.data if isinstance(
                result.data, dict) else json.loads(result.data or "{}")
        except Exception:
            data = {"ok": False, "detail": str(result.data)}

        if data.get("ok"):
            SLACK.chat_postMessage(
                channel=channel_id,
                text=f"✅ Changes applied to `{data.get('emailId')}`. Preview: {data.get('previewUrl')}"
            )
        else:
            SLACK.chat_postMessage(
                channel=channel_id, text=f"⚠️ Failed to apply changes: {data}")

    elif reaction == "x":
        info = pop_pending_feedback(channel_id, ts)   # <-- and here
        if not info:
            return
        SLACK.chat_postMessage(
            channel=channel_id, text="🗑️ Discarded that feedback preview.")

    else:
        # Ignore other reactions without popping the pending entry
        return
