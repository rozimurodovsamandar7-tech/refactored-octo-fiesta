import os
import csv
import logging
from datetime import datetime

import requests
from flask import Flask, request, jsonify
from dotenv import load_dotenv

from faq_config import (
    ALL_FAQ_GROUPS,
    GREETING_KEYWORDS,
    GREETING_ANSWER,
    FALLBACK_ANSWER,
)

load_dotenv()

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ig-bot")

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "istiqbol_verify_token")
PAGE_ACCESS_TOKEN = os.getenv("PAGE_ACCESS_TOKEN", "")
GRAPH_API_VERSION = os.getenv("GRAPH_API_VERSION", "v21.0")
LEADS_FILE = os.path.join(os.path.dirname(__file__), "leads.csv")


def ensure_leads_file():
    if not os.path.exists(LEADS_FILE):
        with open(LEADS_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["vaqt", "instagram_user_id", "xabar_matni", "berilgan_javob"])


def log_lead(sender_id: str, message_text: str, answer: str):
    ensure_leads_file()
    with open(LEADS_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([datetime.now().isoformat(timespec="seconds"), sender_id, message_text, answer])


def find_answer(message_text: str) -> str:
    text = message_text.lower().strip()

    if any(word in text for word in GREETING_KEYWORDS):
        return GREETING_ANSWER

    for item in ALL_FAQ_GROUPS:
        if any(keyword in text for keyword in item["keywords"]):
            return item["answer"]

    return FALLBACK_ANSWER


def send_instagram_reply(recipient_id: str, message_text: str):
    if not PAGE_ACCESS_TOKEN:
        logger.warning("PAGE_ACCESS_TOKEN sozlanmagan.")
        return

    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/me/messages"
    params = {"access_token": PAGE_ACCESS_TOKEN}
    payload = {
        "recipient": {"id": recipient_id},
        "message": {"text": message_text},
    }
    try:
        resp = requests.post(url, params=params, json=payload, timeout=10)
        if resp.status_code != 200:
            logger.error("Instagram API xatosi: %s - %s", resp.status_code, resp.text)
    except requests.RequestException as e:
        logger.error("Instagram API ga ulanishda xato: %s", e)


@app.route("/webhook", methods=["GET"])
def verify_webhook():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return challenge, 200
    return "Verification token noto'g'ri", 403


@app.route("/webhook", methods=["POST"])
def receive_webhook():
    data = request.get_json(force=True, silent=True) or {}

    try:
        for entry in data.get("entry", []):
            for messaging_event in entry.get("messaging", []):
                sender_id = messaging_event.get("sender", {}).get("id")
                message = messaging_event.get("message", {})
                message_text = message.get("text")

                if message.get("is_echo") or not message_text or not sender_id:
                    continue

                answer = find_answer(message_text)
                send_instagram_reply(sender_id, answer)
                log_lead(sender_id, message_text, answer)

    except Exception as e:
        logger.exception("Xabarni qayta ishlashda xato: %s", e)

    return jsonify({"status": "ok"}), 200


@app.route("/", methods=["GET"])
def health_check():
    return "Instagram bot ishlayapti", 200


if __name__ == "__main__":
    ensure_leads_file()
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
