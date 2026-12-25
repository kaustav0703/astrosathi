from dotenv import load_dotenv  # Imports the .env loader
load_dotenv()  # Loads GROQ_API_KEY and ASTRO_API_KEY from your .env file

import os, json, requests  # Built-in tools for reading env keys, parsing JSON, and calling FreeAstrologyAPI
from groq import Groq  # Loads the Groq SDK

client = Groq()  # Connects to Groq using your exported GROQ_API_KEY
ASTRO_KEY = os.environ.get("ASTRO_API_KEY")  # Reads your FreeAstrologyAPI key from the terminal
ASTRO_HEADERS = {"Content-Type": "application/json", "x-api-key": ASTRO_KEY}  # Standard headers required by FreeAstrologyAPI

# Coordinates Tool: Converts a city name into latitude, longitude, and timezone using FreeAstrologyAPI
def get_coordinates(city: str):  # Tool 1: Converts a city name like "Guwahati" into latitude, longitude, and timezone
    url = "https://json.freeastrologyapi.com/geo-details"
    res = requests.post(url, headers=ASTRO_HEADERS, json={"location": city})
    data = res.json()
    if isinstance(data, list) and len(data) > 0:
        top = data[0]  # Picks the best matching city result
        return {
            "place": top.get("complete_name"),
            "latitude": top.get("latitude"),
            "longitude": top.get("longitude"),
            "timezone": top.get("timezone_offset"),
        }
    return {"error": f"Could not find location: {city}"}

# Kundli & Dasha Tool: Generates a full birth chart and Mahadasha timeline using FreeAstrologyAPI
def get_kundli_and_dasha(year: int, month: int, date: int, hours: int, minutes: int, latitude: float, longitude: float, timezone: float):
    base_url = "https://json.freeastrologyapi.com"  # Must include 'json.' subdomain!
    payload = {
        "year": year, "month": month, "date": date,
        "hours": hours, "minutes": minutes, "seconds": 0,
        "latitude": latitude, "longitude": longitude, "timezone": timezone,
        "config": {"observation_point": "topocentric", "ayanamsha": "lahiri", "language": "en"}
    }
    planets_res = requests.post(f"{base_url}/planets/extended", headers=ASTRO_HEADERS, json=payload, timeout=15)
    dasha_res = requests.post(f"{base_url}/vimsottari/maha-dasas", headers=ASTRO_HEADERS, json=payload, timeout=15)

    planets_raw = planets_res.json().get("output", {}) if planets_res.ok else {}
    dasha_raw = dasha_res.json().get("output", {}) if dasha_res.ok else {}

    clean_planets = {}
    if isinstance(planets_raw, dict):
        for name, info in planets_raw.items():
            if isinstance(info, dict):
                clean_planets[name] = {
                    "sign": info.get("zodiac_sign_name"),
                    "house": info.get("house_number"),
                    "nakshatra": info.get("nakshatra_name"),
                    "retrograde": info.get("isRetro"),
                }

    return json.dumps({"planets": clean_planets, "maha_dasas": dasha_raw}, separators=(",", ":"))



tools = [
    {
        "type": "function",
        "function": {
            "name": "get_coordinates",
            "description": "Get latitude, longitude, and timezone for a birth city name.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string", "description": "City name, e.g., Guwahati"}},
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_kundli_and_dasha",
            "description": "Calculate Vedic birth chart and Vimsottari Mahadasha periods using birth details and coordinates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "year": {"type": "integer"},
                    "month": {"type": "integer"},
                    "date": {"type": "integer"},
                    "hours": {"type": "integer", "description": "24-hour format (0-23)"},
                    "minutes": {"type": "integer"},
                    "latitude": {"type": "number"},
                    "longitude": {"type": "number"},
                    "timezone": {"type": "number"},
                },
                "required": ["year", "month", "date", "hours", "minutes", "latitude", "longitude", "timezone"],
            },
        },
    },
]

available_tools = {"get_coordinates": get_coordinates, "get_kundli_and_dasha": get_kundli_and_dasha}

SYSTEM_PROMPT = """You are AstroSathi, a warm, conversational Indian Vedic astrologer chatting on WhatsApp.
- Keep EVERY reply short, crisp, and easy to read (max 3-5 short sentences or 3 bullet points—NEVER write long essays or giant tables).
- If the user has NOT yet provided their Name, Date of Birth, exact Birth Time, and Birth City, politely ask for all four details in one short message before calling any tools.
- Once you have all four details, silently fetch their coordinates and Kundli using get_coordinates and get_kundli_and_dasha, greet them by name, share ONLY their Ascendant (Lagna), Moon sign (Rashi), and current Mahadasha in 2 lines, and ask what they want to explore first (Career, Marriage, or Finance).
- Answer ONLY the specific question they ask next, citing 1-2 relevant houses/planets and ending with one natural follow-up question.
- Ignore outer planets like Uranus, Neptune, and Pluto (use traditional 9 Vedic Grahas only).
- Speak in friendly English (or Hinglish if the user writes in Hindi/Hinglish)."""


def run_astro_agent(messages: list) -> tuple[str, list]:
    """Runs one turn of the Groq tool-calling loop and returns (reply_text, updated_messages)."""
    # Keep system prompt + most recent 12 messages so token count stays well under Groq's 8,000 TPM limit
    trimmed_messages = [messages[0]] + messages[-12:] if len(messages) > 13 else messages

    while True:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=trimmed_messages,
            tools=tools,
        )
        msg = response.choices[0].message
        msg_dict = msg.model_dump(exclude_none=True)
        trimmed_messages.append(msg_dict)
        messages.append(msg_dict)

        if not msg.tool_calls:
            return msg.content, messages

        for tool_call in msg.tool_calls:
            fn_name = tool_call.function.name
            args = json.loads(tool_call.function.arguments)
            result = available_tools[fn_name](**args)
            tool_msg = {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": str(result),
            }
            trimmed_messages.append(tool_msg)
            messages.append(tool_msg)



if __name__ == "__main__":
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    print("AstroSathi is live! Type 'exit' to quit.\n")
    while True:
        user_text = input("You: ")
        if user_text.strip().lower() in ["exit", "quit"]:
            break
        messages.append({"role": "user", "content": user_text})
        reply, messages = run_astro_agent(messages)
        print(f"\nAstroSathi: {reply}\n")
