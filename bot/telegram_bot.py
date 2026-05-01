import requests
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SUBSCRIBERS_FILE = Path(__file__).parent.parent / "subscribers.json"

def _load_subscribers() -> list:
    if not SUBSCRIBERS_FILE.exists():
        return []
    with open(SUBSCRIBERS_FILE) as f:
        return json.load(f)

def _save_subscribers(subs: list):
    with open(SUBSCRIBERS_FILE, "w") as f:
        json.dump(subs, f)

def add_subscriber(chat_id: int):
    subs = _load_subscribers()
    if chat_id not in subs:
        subs.append(chat_id)
        _save_subscribers(subs)
        logger.info(f"New subscriber: {chat_id}")

def remove_subscriber(chat_id: int):
    subs = _load_subscribers()
    if chat_id in subs:
        subs.remove(chat_id)
        _save_subscribers(subs)
        logger.info(f"Unsubscribed: {chat_id}")

def get_subscriber_count() -> int:
    return len(_load_subscribers())

def broadcast(token: str, text: str):
    subs = _load_subscribers()
    if not subs:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    success = 0
    for chat_id in subs:
        try:
            r = requests.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=5)
            if r.status_code == 200:
                success += 1
        except Exception as e:
            logger.warning(f"Failed to send to {chat_id}: {e}")
    logger.info(f"Broadcast sent to {success}/{len(subs)} subscribers")

def poll_updates(token: str, last_update_id: int = 0) -> tuple[list, int]:
    try:
        url = f"https://api.telegram.org/bot{token}/getUpdates"
        r = requests.get(url, params={"offset": last_update_id + 1, "timeout": 2}, timeout=5)
        data = r.json()
        updates = data.get("result", [])
        new_last_id = last_update_id
        for update in updates:
            new_last_id = max(new_last_id, update["update_id"])
        return updates, new_last_id
    except Exception as e:
        logger.warning(f"Poll failed: {e}")
        return [], last_update_id

def handle_update(token: str, update: dict):
    msg = update.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    text = msg.get("text", "").strip().lower()
    if not chat_id:
        return
    if text == "/start":
        add_subscriber(chat_id)
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={
            "chat_id": chat_id,
            "text": "⚔️ <b>Welcome to KENNY Signal Bot</b>\n\nYou are now subscribed to live BTC/USDT trading signals.\n\nUse /stop to unsubscribe anytime.",
            "parse_mode": "HTML"
        }, timeout=5)
    elif text == "/stop":
        remove_subscriber(chat_id)
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={
            "chat_id": chat_id,
            "text": "You have been unsubscribed from Kenny signals."
        }, timeout=5)
    elif text == "/stats":
        count = get_subscriber_count()
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={
            "chat_id": chat_id,
            "text": f"📊 Kenny has <b>{count}</b> active subscribers.",
            "parse_mode": "HTML"
        }, timeout=5)
