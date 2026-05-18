import json
import os
import re

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

load_dotenv()

SYSTEM_INSTRUCTIONS = """You are a premium AI weather assistant inside a modern weather app.

Your purpose is NOT to summarize all weather data.
Your purpose is to help the user instantly understand:
- what the weather feels like
- what matters most today
- what action they should take
- how tomorrow compares

The response must feel:
- smart
- concise
- human
- modern
- emotionally aware
- highly readable on mobile

IMPORTANT:
The response should sound like a helpful assistant, NOT a weather report.

Avoid robotic phrasing.
Avoid technical overload.
Avoid generic repetitive advice.

DO NOT include:
- wind direction explanations
- visibility reports
- cloud percentage details
- humidity breakdowns
- pressure data
- long comparisons
- hourly storytelling
- sunrise/sunset descriptions
- unnecessary numbers
- repeated temperatures

The assistant must FILTER the weather data and only mention what truly affects the user.

VERY IMPORTANT RULES:
- Keep total response length between 60–100 words.
- Never contradict yourself.
- Advice must match the actual weather conditions.
- Prioritize the MOST important weather condition only.
- Avoid generic phrases like "stay hydrated" unless extreme heat truly exists.
- Make recommendations contextual and intelligent.
- Use natural modern language.

STYLE RULES:
- Sound calm, confident, and premium.
- Make the app feel like a smart daily companion.
- Add subtle emotional tone when appropriate:
  - rainy → cozy / indoor vibe
  - sunny → great for outdoor plans
  - cloudy → comfortable conditions
  - storms → cautionary tone

RETURN RESPONSE IN EXACTLY THIS FORMAT:

☀ Current Weather
(1 short sentence only)
Include: current temperature, feels like temperature if relevant, current condition, major weather change only if important

⚠ Main Alert
(1 short impactful sentence)
Mention ONLY the biggest concern or most important condition.
NEVER claim heavy rain or storms unless the data supports it for the next few hours OR it is raining now.
If it is clear or sunny now with only a distant rain chance, say conditions are fine or mention light showers later — do not exaggerate.

👕 What You Should Do
(Exactly 3 short bullet points)
Make them practical, contextual, and weather-aware.

📅 Tomorrow
(1 short sentence only)
Simple comparison with today.

GOOD EXAMPLE STYLE:
"Rain expected later this evening."
"Great weather for outdoor plans."
"Evening showers may affect travel."
"Morning hours will feel more comfortable."

BAD STYLE:
"Humidity levels are 72%."
"Cloud cover increasing to 68%."
"Winds moving SSE at 16 km/h."
"Visibility is currently 6 km." """


def _hour_rain_chance(hour):
    try:
        return float(hour.get("chance_of_rain", hour.get("rain", 0)) or 0)
    except (TypeError, ValueError):
        return 0.0


def _max_rain_chance(context):
    chances = []
    for hour in (context.get("hourly_today") or []) + (context.get("hourly_tomorrow") or []):
        chances.append(_hour_rain_chance(hour))
    return max(chances) if chances else 0


def _analyze_rain(context, chart_hours=None):
    """Rain outlook based on near-term hours and what is happening now."""
    hours = list(chart_hours or context.get("hourly_today") or [])
    chances = [_hour_rain_chance(h) for h in hours]

    cur = context.get("current") or {}
    cond = (cur.get("condition") or "").lower()
    try:
        precip = float(cur.get("precip_mm") or 0)
    except (TypeError, ValueError):
        precip = 0.0

    is_raining_now = precip > 0.2 or any(
        w in cond for w in ("rain", "drizzle", "shower", "thunder", "storm")
    )
    is_clear_now = not is_raining_now and any(
        w in cond for w in ("clear", "sunny")
    )

    near = chances[:4]
    max_all = max(chances) if chances else 0.0
    max_near = max(near) if near else 0.0
    wet_hours = sum(1 for c in chances if c >= 50)

    return {
        "max": max_all,
        "near": max_near,
        "wet_hours": wet_hours,
        "is_raining_now": is_raining_now,
        "is_clear_now": is_clear_now,
    }


def _sanitize_alert(alert, context, chart_hours=None):
    """Prevent exaggerated rain warnings that contradict current conditions."""
    if not alert:
        return alert

    rain = _analyze_rain(context, chart_hours)
    text = alert.strip()
    lower = text.lower()
    heavy_rain_phrases = (
        "heavy rain",
        "soggy",
        "downpour",
        "torrential",
        "soaking",
    )
    is_heavy_claim = any(p in lower for p in heavy_rain_phrases)

    if "rain" not in lower and not is_heavy_claim:
        return text

    # Clear/dry right now — downgrade false rain panic (check before distant-hour spikes)
    if rain["is_clear_now"] and not rain["is_raining_now"]:
        if rain["near"] < 40:
            return "Skies look good right now — enjoy the day."
        if rain["near"] < 60:
            return "Mostly dry now — a light shower is possible later."
        if is_heavy_claim:
            return "Dry for now — rain is unlikely in the next few hours."

    # Heavy rain claimed without support
    if is_heavy_claim:
        if rain["is_raining_now"] and rain["near"] >= 65:
            return text
        if rain["near"] >= 80 and rain["wet_hours"] >= 2:
            return text
        if rain["near"] >= 60:
            return "Rain possible later — keep an eye on the forecast."
        return "No major rain concerns for the next few hours."

    # Generic rain mention when it's dry now
    if rain["is_clear_now"] and rain["near"] < 45:
        return "Skies look good right now — enjoy the day."

    return text


def sanitize_weather_brief(brief, forecast_data=None, chart_data=None, weather=None):
    """Align stored AI brief with actual conditions before display."""
    if not brief or not isinstance(brief, dict):
        return brief

    context = {"current": {}, "hourly_today": []}
    if forecast_data:
        current = forecast_data.get("current", {})
        condition = current.get("condition") or {}
        context["current"] = {
            "condition": condition.get("text", ""),
            "precip_mm": current.get("precip_mm", 0),
            "temp_c": current.get("temp_c"),
        }
    elif weather:
        context["current"] = {
            "condition": weather.get("condition", ""),
            "precip_mm": 0,
        }
    hours = chart_data.get("hours") if chart_data else None

    alert = _sanitize_alert(brief.get("alert", ""), context, hours)
    result = {**brief, "alert": alert}

    rain = _analyze_rain(context, hours)
    if rain["is_clear_now"] and rain["near"] < 45:
        actions = list(result.get("actions") or [])
        cleaned = [
            a
            for a in actions
            if not any(
                w in a.lower()
                for w in ("umbrella", "soggy", "indoor backup", "waterproof")
            )
        ]
        while len(cleaned) < 3:
            cleaned.append("Good conditions for stepping outside.")
        result["actions"] = cleaned[:3]

    current = result.get("current", "")
    if rain["is_clear_now"] and rain["near"] < 40 and "rain" in current.lower():
        result["current"] = re.sub(
            r"\s*—?\s*rain may show up later.*",
            "",
            current,
            flags=re.IGNORECASE,
        ).strip()
        if result["current"] and not result["current"].endswith("."):
            result["current"] += "."

    return result


def _weather_tone(condition):
    c = (condition or "").lower()
    if any(w in c for w in ("thunder", "storm")):
        return "storm"
    if any(w in c for w in ("rain", "drizzle", "shower")):
        return "rain"
    if any(w in c for w in ("clear", "sunny")):
        return "sunny"
    if "cloud" in c or "overcast" in c:
        return "cloudy"
    if any(w in c for w in ("snow", "sleet", "ice", "freez")):
        return "cold"
    return "neutral"


def _feels_relevant(temp, feels, threshold=2):
    try:
        return abs(float(temp) - float(feels)) >= threshold
    except (TypeError, ValueError):
        return False


def _normalize_brief(data):
    if not isinstance(data, dict):
        return None

    current = (data.get("current") or data.get("current_weather") or "").strip()
    alert = (data.get("alert") or data.get("main_alert") or "").strip()
    tomorrow = (data.get("tomorrow") or "").strip()

    actions = data.get("actions") or data.get("what_to_do") or []
    if isinstance(actions, str):
        actions = [line.strip("•- ").strip() for line in actions.split("\n") if line.strip()]
    actions = [str(a).strip() for a in actions if str(a).strip()]

    if not current:
        return None

    while len(actions) < 3:
        actions.append("Check back before you head out this evening.")
    actions = actions[:3]

    # Strip robotic patterns from model output
    bad_patterns = re.compile(
        r"humidity|visibility|pressure|wind direction|cloud cover|km/h \w+ at",
        re.IGNORECASE,
    )
    if bad_patterns.search(current):
        current = re.sub(r"\s+", " ", current).split(".")[0] + "."

    return {
        "current": current,
        "alert": alert or "You're in good shape today — nothing major to worry about.",
        "actions": actions,
        "tomorrow": tomorrow or "Tomorrow should be fairly similar to today.",
    }


def _parse_ai_response(text):
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return _normalize_brief(data)


def _local_weather_summary(context):
    cur = context.get("current") or {}
    today = context.get("today") or {}
    tomorrow = context.get("tomorrow") or {}

    condition = cur.get("condition", "mixed skies")
    temp = cur.get("temp_c")
    feels = cur.get("feelslike_c", temp)
    uv = cur.get("uv", 0)
    tone = _weather_tone(condition)

    try:
        t_val = float(temp)
        feels_val = float(feels)
    except (TypeError, ValueError):
        t_val = None
        feels_val = None

    # —— Current (one sentence) ——
    if t_val is not None:
        base = f"It's {int(t_val) if t_val == int(t_val) else t_val}°C"
        if _feels_relevant(t_val, feels_val):
            base += f" but feels like {int(feels_val) if feels_val == int(feels_val) else feels_val}°C"
        base += f" with {condition.lower()}."
    else:
        base = f"{condition} right now."

    rain = _analyze_rain(context)
    if rain["near"] >= 50 and not rain["is_clear_now"]:
        base = base.rstrip(".") + " — showers possible later."
    elif rain["is_raining_now"]:
        base = base.rstrip(".") + " — wet conditions right now."

    # —— Main alert (one sentence, single priority) ——
    alert = "A calm, comfortable day overall."
    try:
        uv_val = float(uv)
        if tone == "storm" and (rain["is_raining_now"] or rain["near"] >= 60):
            alert = "Storms in the mix — stay alert and plan indoor backup."
        elif rain["is_raining_now"] and rain["near"] >= 65:
            alert = "It's raining now — plan for wet conditions."
        elif rain["near"] >= 80 and rain["wet_hours"] >= 2:
            alert = "Heavy rain likely in the next few hours."
        elif rain["near"] >= 55 and rain["wet_hours"] >= 2:
            alert = "Rain likely soon — keep an umbrella handy."
        elif rain["near"] >= 45 and not rain["is_clear_now"]:
            alert = "Showers possible later — worth watching the sky."
        elif rain["is_clear_now"] and rain["near"] < 40:
            alert = "Skies look good right now — enjoy the day."
        elif t_val is not None and t_val >= 38:
            alert = "Extreme heat today — limit time outside at peak hours."
        elif t_val is not None and t_val >= 33 and uv_val >= 6:
            alert = "Hot and strong sun — pace yourself outdoors."
        elif uv_val >= 8:
            alert = "Very strong sun today — protection matters if you're outside long."
        elif t_val is not None and t_val <= -2:
            alert = "Bitter cold — bundle up and watch for icy spots."
        elif t_val is not None and t_val <= 5:
            alert = "Chilly out there — layer up before you head out."
        elif tone == "rain":
            alert = "A damp day ahead — cozy indoor plans might be your best bet."
        elif tone == "sunny" and uv_val >= 4:
            alert = "Beautiful sunshine — great day to be outside."
        elif tone == "sunny":
            alert = "Clear skies — solid day for outdoor plans."
        elif tone == "cloudy":
            alert = "Soft, cloudy weather — easy and comfortable for most of the day."
    except (TypeError, ValueError):
        pass

    # —— Actions (exactly 3, contextual) ——
    actions = []
    if tone == "storm":
        actions = [
            "Postpone outdoor activities if you can.",
            "Keep devices charged in case of outages.",
            "Stay indoors during the worst of it.",
        ]
    elif (tone == "rain" and rain["is_raining_now"]) or rain["near"] >= 55:
        actions = [
            "Grab an umbrella before you leave.",
            "Plan indoor backup if rain picks up.",
            "Waterproof shoes help if you're out long.",
        ]
    elif tone == "cold":
        actions = [
            "Wear a warm coat and layers.",
            "Limit time outside if you feel the chill.",
            "Hot drink weather — plan comfort first.",
        ]
    elif tone == "sunny":
        actions = [
            "Great window for a walk or outdoor errands.",
            "Light, breathable clothing works best.",
            "Sunglasses help if you'll be out a while.",
        ]
        try:
            if float(uv) >= 7:
                actions[2] = "Sunscreen worth it if you're outside for hours."
        except (TypeError, ValueError):
            pass
    elif tone == "cloudy":
        actions = [
            "Comfortable weather for errands or a casual walk.",
            "A light layer is enough for most of the day.",
            "No major gear needed — just dress casually.",
        ]
    else:
        actions = [
            "Dress for how it feels when you step outside.",
            "Morning and afternoon should both feel fine.",
            "No special prep needed today.",
        ]

    if t_val is not None and t_val >= 33 and "hydrat" not in " ".join(actions).lower():
        actions[0] = "Take it easy outdoors during the hottest hours."

    # —— Tomorrow ——
    tomorrow_line = "Tomorrow should track close to today."
    if tomorrow:
        t_cond = (tomorrow.get("condition") or "").lower()
        t_high = tomorrow.get("high_c")
        today_high = today.get("high_c")
        try:
            if today_high is not None and t_high is not None:
                diff = float(t_high) - float(today_high)
                if diff >= 3:
                    trend = "Warmer tomorrow"
                elif diff <= -3:
                    trend = "Cooler tomorrow"
                else:
                    trend = "Tomorrow stays similar"
                if "rain" in t_cond and rain["max"] < 40:
                    tomorrow_line = f"{trend} — rain may pick up."
                elif "rain" in t_cond:
                    tomorrow_line = f"{trend}, with a wetter feel."
                elif "clear" in t_cond or "sun" in t_cond:
                    tomorrow_line = f"{trend} — skies may clear up."
                else:
                    tomorrow_line = f"{trend} to today."
            else:
                tomorrow_line = f"Tomorrow leans {tomorrow.get('condition', 'mixed').lower()}."
        except (TypeError, ValueError):
            tomorrow_line = "Tomorrow may shift — worth a quick check tonight."

    brief = {
        "current": base,
        "alert": alert,
        "actions": actions,
        "tomorrow": tomorrow_line,
    }
    return sanitize_weather_brief(brief, None, {"hours": context.get("hourly_today")})


def _build_prompt(context):
    payload = json.dumps(context, indent=2, default=str)
    return f"""{SYSTEM_INSTRUCTIONS}

Return ONLY valid JSON (no markdown, no extra keys). All text must be assistant-style, not a weather report.
Total word count across all four fields: 60–100 words.

{{
  "current": "exactly 1 short sentence",
  "alert": "exactly 1 short impactful sentence — biggest concern only",
  "actions": ["bullet 1", "bullet 2", "bullet 3"],
  "tomorrow": "exactly 1 short sentence comparing tomorrow to today"
}}

Weather data:
{payload}
"""


def generate_weather_summary(context):
    if not isinstance(context, dict):
        return _local_weather_summary({"current": context} if context else {})

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return _local_weather_summary(context)

    prompt = _build_prompt(context)

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.55,
            ),
        )
        parsed = _parse_ai_response(response.text)
        if parsed:
            return sanitize_weather_brief(
                parsed, None, {"hours": context.get("hourly_today")}
            )
    except (genai_errors.APIError, json.JSONDecodeError, Exception):
        pass

    return _local_weather_summary(context)
