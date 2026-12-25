import os, json, requests
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Request, BackgroundTasks, HTTPException
from upstash_redis import Redis
from astro_agent import run_astro_agent, SYSTEM_PROMPT

app = FastAPI()

# Connects to your free Upstash Redis database
redis = Redis(
    url=os.environ["UPSTASH_REDIS_REST_URL"],
    token=os.environ["UPSTASH_REDIS_REST_TOKEN"],
)

WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "astrosathi_secret_123")


def send_whatsapp_message(to_phone: str, text: str):
    host = "graph.facebook.com"
    url = f"https://{host}/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": text},
    }
    res = requests.post(url, headers=headers, json=payload, timeout=10)
    print("Meta Reply Status:", res.status_code, res.text)



def process_user_message(user_phone: str, user_text: str):
    session_key = f"chat:{user_phone}"

    # Lets users type 'reset' anytime to enter new birth details
    if user_text.strip().lower() in ["reset", "restart", "new chart"]:
        redis.delete(session_key)
        send_whatsapp_message(
            user_phone,
            "🔄 Chat reset! Send your Name, Date of Birth, Birth Time, and Birth City to start fresh.",
        )
        return

    # Load previous messages for this phone number from Redis
    saved = redis.get(session_key)
    messages = json.loads(saved) if saved else [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.append({"role": "user", "content": user_text})

    # Run AstroSathi and save updated conversation back to Redis (expires in 24 hrs)
    reply_text, updated_messages = run_astro_agent(messages)
    redis.set(session_key, json.dumps(updated_messages), ex=86400)

    send_whatsapp_message(user_phone, reply_text)


# 1. Meta Webhook Verification Endpoint
@app.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    if params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == VERIFY_TOKEN:
        return int(params.get("hub.challenge"))
    raise HTTPException(status_code=403, detail="Invalid verify token")


# 2. Incoming WhatsApp Messages Endpoint
@app.post("/webhook")
async def receive_message(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()
    try:
        entry = data["entry"][0]["changes"][0]["value"]
        if "messages" in entry:
            msg = entry["messages"][0]
            if msg["type"] == "text":
                user_phone = msg["from"]
                user_text = msg["text"]["body"]
                background_tasks.add_task(process_user_message, user_phone, user_text)
    except (KeyError, IndexError):
        pass
    return {"status": "ok"}
