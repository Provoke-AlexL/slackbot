import os
import json
import requests
from html import escape
from fastmcp import Client
from slack_sdk import WebClient
from openai import AzureOpenAI
from utils.state import remember_last_email_id
# Initialize Azure client
openai_client = AzureOpenAI(
    api_key=os.environ["AZURE_OPENAI_KEY"],
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"]
)

# MCP server config
config = {
    "mcpServers": {
        "copy": {
            "url": os.environ["MCP_SERVER_URL"]
        }
    }
}

DEPLOYMENT_NAME = os.environ["AZURE_OPENAI_DEPLOYMENT"]


# --- Known-good HubSpot DnD base (keeps the canvas editable) ---
BASE_EMAIL_PAYLOAD = {
    "type": "BATCH_EMAIL",
    "language": "en",
    "isTransactional": False,
    "sendOnPublish": False,
    "subscriptionDetails": {
        "subscriptionId": os.environ["HUBSPOT_SUBSCRIPTION_ID"],
        "officeLocationId": os.environ["HUBSPOT_OFFICE_LOCATION_ID"]
    },
    "from": {
        "fromName": os.environ.get("HUBSPOT_FROM_NAME", "Provoke Solutions"),
        "replyTo": os.environ.get("HUBSPOT_REPLY_TO", "no-reply@yourdomain.com")
    },
    "to": {
        "contactIds": {"include": [], "exclude": []},
        "contactLists": {"include": [], "exclude": []},
        "suppressGraymail": True
    },
    "content": {
        "templatePath": "@hubspot/email/dnd/plain_text_2.html",
        "styleSettings": {
            "backgroundColor": "#fffffe",
            "backgroundImageType": "REPEAT",
            "bodyBorderWidth": 1.0,
            "bodyColor": "#fffffe",
            "headingOneFont": {"size": 22, "color": "#595959"},
            "headingTwoFont": {"size": 20, "color": "#595959"},
            "linksFont": {"underline": True, "color": "#2d50a8"},
            "primaryFont": "Helvetica,Arial,sans-serif",
            "primaryFontColor": "#595959",
            "primaryFontLineHeight": "150%",
            "primaryFontSize": 16.0
        },
        "flexAreas": {
            "main": {
                "boxed": False,
                "isSingleColumnFullWidth": False,
                "sections": [
                    {
                        "id": "section-0",
                        "columns": [
                            {"id": "column-0-0", "width": 12,
                                "widgets": ["module-0-0-0"]}
                        ],
                        "style": {
                            "backgroundColor": "#fffffe",
                            "backgroundType": "FULL",
                            "breakpointStyles": {
                                "default": {"hidden": False, "paddingTop": "0px", "paddingBottom": "0px"},
                                "mobile": {"hidden": False, "paddingTop": "0px", "paddingBottom": "0px"}
                            },
                            "stack": "LEFT_TO_RIGHT"
                        }
                    },
                    {
                        "id": "section-1",
                        "columns": [
                            {"id": "column-1-0", "width": 12,
                                "widgets": ["module-1-0-0"]}
                        ],
                        "style": {
                            "backgroundColor": "#fffffe",
                            "backgroundType": "FULL",
                            "breakpointStyles": {
                                "default": {"hidden": False, "paddingTop": "0px", "paddingBottom": "0px"},
                                "mobile": {"hidden": False, "paddingTop": "0px", "paddingBottom": "0px"}
                            },
                            "stack": "LEFT_TO_RIGHT"
                        }
                    }
                ]
            }
        },
        "widgets": {
            "preview_text": {
                "id": "preview_text",
                "name": "preview_text",
                "type": "text",
                "label": "Preview Text",
                "order": 0,
                "styles": {
                    "breakpointStyles": {"default": {"hidden": False}, "mobile": {"hidden": False}}
                },
                "body": {"value": ""}
            },
            "module-0-0-0": {
                "id": "module-0-0-0",
                "type": "module",
                "name": "module-0-0-0",
                "path": "@hubspot/rich_text",
                "order": 2,
                "styles": {
                    "breakpointStyles": {"default": {"hidden": False}, "mobile": {"hidden": False}}
                },
                "body": {
                    "hs_enable_module_padding": True,
                    "hs_wrapper_css": {
                        "padding-top": "20px",
                        "padding-right": "20px",
                        "padding-bottom": "34px",
                        "padding-left": "20px"
                    },
                    "schema_version": 2,
                    "html": "<h2 style=\"font-size:22px;line-height:125%;font-weight:normal;color:#595959;\">Hello {{contact.firstname}},</h2>"
                }
            },
            "module-1-0-0": {
                "id": "module-1-0-0",
                "type": "module",
                "name": "module-1-0-0",
                "path": "@hubspot/email_footer",
                "order": 3,
                "styles": {
                    "breakpointStyles": {"default": {"hidden": False}, "mobile": {"hidden": False}}
                },
                "body": {
                    "hs_enable_module_padding": True,
                    "hs_wrapper_css": {
                        "padding-top": "0px",
                        "padding-right": "0px",
                        "padding-bottom": "25px",
                        "padding-left": "0px"
                    },
                    "unsubscribe_link_type": "both",
                    "font": {
                        "font_set": "DEFAULT",
                        "font": "Helvetica,Arial,sans-serif",
                        "color": "#595959",
                        "size": {"units": "px", "value": 15}
                    },
                    "link_font": {
                        "font": "Helvetica,Arial,sans-serif",
                        "color": "#4666b6",
                        "size": {"units": "px", "value": 15},
                        "styles": {"bold": False, "italic": False, "underline": True}
                    },
                    "footer_html": (
                        "<p style=\"font-size:15px;line-height:125%;text-align:left;color:#595959;\">"
                        "{{site_settings.company_name}}, {{site_settings.company_street_address_1}}, "
                        "{{site_settings.company_street_address_2}}, {{site_settings.company_city}}, "
                        "{{site_settings.company_state}}</p>"
                        "<p style=\"font-size:15px;line-height:125%;text-align:left;\">"
                        "<a href=\"{{ unsubscribe_link_all }}\" data-unsubscribe=\"true\">Unsubscribe</a>&nbsp;&nbsp;"
                        "<a href=\"{{ unsubscribe_link }}\" data-unsubscribe=\"true\">Manage preferences</a></p>"
                    )
                }
            }
        }
    }
}


def build_payload_from_mcp(base: dict, mcp_obj: dict, brand: str, task: str) -> dict:
    """Start from a known-good base and layer in only subject, preview_text, and main body HTML from MCP."""
    out = json.loads(json.dumps(base))  # deep copy
    out["name"] = f"{brand} - {task}"
    out["subject"] = mcp_obj.get("subject") or f"{brand} - {task}"

    # preview text
    try:
        pre = mcp_obj["content"]["widgets"]["preview_text"]["body"]["value"]
        out["content"]["widgets"]["preview_text"]["body"]["value"] = pre
    except Exception:
        pass

    # main rich text body
    try:
        html = mcp_obj["content"]["widgets"]["module-0-0-0"]["body"]["html"]
        out["content"]["widgets"]["module-0-0-0"]["body"]["html"] = html
    except Exception:
        # if MCP sent a single HTML string instead of the nested structure
        html = mcp_obj.get("html")
        if html:
            out["content"]["widgets"]["module-0-0-0"]["body"]["html"] = html

    # keep modules referenced and visible (belt & suspenders)
    for key in ("preview_text", "module-0-0-0", "module-1-0-0"):
        w = out["content"]["widgets"].get(key, {})
        styles = w.setdefault("styles", {}).setdefault("breakpointStyles", {})
        styles.setdefault("default", {}).setdefault("hidden", False)
        styles.setdefault("mobile", {}).setdefault("hidden", False)
        out["content"]["widgets"][key] = w

    # ensure placements exist
    sections = out["content"]["flexAreas"]["main"]["sections"]
    if "module-0-0-0" not in sections[0]["columns"][0]["widgets"]:
        sections[0]["columns"][0]["widgets"].append("module-0-0-0")
    if "module-1-0-0" not in sections[1]["columns"][0]["widgets"]:
        sections[1]["columns"][0]["widgets"].append("module-1-0-0")

    return out


async def parse_input_with_llm(text: str) -> dict:
    prompt = (
        "Extract the brand and task from the following message. "
        "Return only a JSON object with keys 'brand' and 'task'. No other text.\n\n"
        f"Message: {text}\n\nOutput:"
    )
    try:
        response = openai_client.chat.completions.create(
            model=DEPLOYMENT_NAME,
            messages=[{"role": "user", "content": prompt}],
            temperature=1,
        )
        print(response)
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print("LLM parsing failed:", e)
        return {"brand": None, "task": None}


async def process_copygen(text, user_id, channel_id, response_url):
    parsed = await parse_input_with_llm(text)
    brand = parsed.get("brand")
    task = parsed.get("task")

    if not brand or not task:
        requests.post(response_url, json={
            "response_type": "ephemeral",
            "text": "❗ I couldn't understand your request. Try `/copygen write a launch email for Nike`"
        })
        return

    # Call MCP copy tool
    client = Client(config)
    async with client:
        result = await client.call_tool("copy", {
            "brand": brand,
            "task": task
        })
    raw = (result.data or "").strip()

    #  Parse MCP output and merge into known-good base
    try:
        mcp_obj = json.loads(raw)
        payload = build_payload_from_mcp(
            BASE_EMAIL_PAYLOAD, mcp_obj, brand, task)
    except Exception:
        # Fallback: if MCP returned plain text, wrap it into the base payload
        safe = escape(raw)
        payload = json.loads(json.dumps(BASE_EMAIL_PAYLOAD))  # deep copy
        payload["name"] = f"{brand} - {task}"
        payload["subject"] = f"{brand} - {task}"
        payload["content"]["widgets"]["preview_text"]["body"]["value"] = ""
        payload["content"]["widgets"]["module-0-0-0"]["body"]["html"] = (
            "<h2 style=\"font-size:22px;line-height:125%;font-weight:normal;color:#595959;\">"
            "Hello {{contact.firstname}},</h2>"
            f"<p style=\"font-size:16px;line-height:150%;color:#595959;white-space:pre-wrap;\">{safe}</p>"
        )

    # POST to HubSpot
    try:
        hs_response = requests.post(
            "https://api.hubapi.com/marketing/v3/emails",
            headers={
                "Authorization": f"Bearer {os.environ['HUBSPOT_API_KEY']}",
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            json=payload,
            timeout=30
        )
    except Exception as e:
        requests.post(response_url, json={
            "response_type": "ephemeral",
            "text": f"⚠️ Network error creating HubSpot draft: {e}"
        })
        return

    # Respond back in Slack
    try:
        hs_response.raise_for_status()
        hs_data = hs_response.json()
    except Exception:
        text = hs_response.text[:800]
        requests.post(response_url, json={
            "response_type": "ephemeral",
            "text": f"⚠️ HubSpot error: {hs_response.status_code} {text}"
        })
        return

    email_id = hs_data.get("id")
    if email_id:
        # NEW: remember the most recent id for this channel
        remember_last_email_id(channel_id, email_id)
        portal_id = os.environ["HUBSPOT_PORTAL_ID"]
        preview_url = f"https://app.hubspot.com/email/{portal_id}/edit/{email_id}/content"
        WebClient(token=os.environ["SLACK_BOT_TOKEN"]).chat_postMessage(
            channel=channel_id,
            text=f"✅ Draft created for *{brand}* — `{task}`\nPreview: {preview_url}"
        )
        portal_id = os.environ["HUBSPOT_PORTAL_ID"]
        preview_url = f"https://app.hubspot.com/email/{portal_id}/edit/{email_id}/content"
        WebClient(token=os.environ["SLACK_BOT_TOKEN"]).chat_postMessage(
            channel=channel_id,
            text=f"✅ Draft created for *{brand}* — `{task}`\nPreview: {preview_url}"
        )
    else:
        requests.post(response_url, json={
            "response_type": "ephemeral",
            "text": f"⚠️ HubSpot returned no ID. Raw: {hs_data}"
        })
