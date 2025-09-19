# slackbot/utils/state.py
import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, Optional

_STATE_FILE = Path(os.environ.get(
    "SLACKBOT_STATE_FILE", "/tmp/slack_state.json"))
_LOCK = threading.Lock()


def _load() -> Dict[str, Any]:
    if not _STATE_FILE.exists():
        return {"last_email_id_by_channel": {}, "pending_payloads": {}, "pending_feedback": {}}
    try:
        return json.loads(_STATE_FILE.read_text() or "{}")
    except Exception:
        return {"last_email_id_by_channel": {}, "pending_payloads": {}, "pending_feedback": {}}


def _save(data: Dict[str, Any]) -> None:
    _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    _STATE_FILE.write_text(json.dumps(data))


# --- Remember most recent HubSpot email id per channel ---
def remember_last_email_id(channel_id: str, email_id: str) -> None:
    with _LOCK:
        data = _load()
        data.setdefault("last_email_id_by_channel", {})[channel_id] = email_id
        _save(data)


def get_last_email_id(channel_id: str) -> Optional[str]:
    with _LOCK:
        return _load().get("last_email_id_by_channel", {}).get(channel_id)


# --- Pending copy payloads (if you ever re-enable preview/commit flow) ---
def put_pending_payload(channel_id: str, ts: str, info: Dict[str, Any]) -> None:
    key = f"{channel_id}:{ts}"
    with _LOCK:
        data = _load()
        data.setdefault("pending_payloads", {})[key] = info
        _save(data)


def pop_pending_payload(channel_id: str, ts: str) -> Optional[Dict[str, Any]]:
    key = f"{channel_id}:{ts}"
    with _LOCK:
        data = _load()
        pending = data.get("pending_payloads", {})
        info = pending.pop(key, None)
        _save(data)
        return info


# --- Pending feedback previews (for reaction approval) ---
def put_pending_feedback(channel_id: str, ts: str, info: Dict[str, Any]) -> None:
    key = f"{channel_id}:{ts}"
    with _LOCK:
        data = _load()
        data.setdefault("pending_feedback", {})[key] = info
        _save(data)


def pop_pending_feedback(channel_id: str, ts: str) -> Optional[Dict[str, Any]]:
    key = f"{channel_id}:{ts}"
    with _LOCK:
        data = _load()
        pending = data.get("pending_feedback", {})
        info = pending.pop(key, None)
        _save(data)
        return info
