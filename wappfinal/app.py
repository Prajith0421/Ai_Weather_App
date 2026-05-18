import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session, url_for
from services.ai_service import generate_weather_summary, sanitize_weather_brief
import requests

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
API_KEY = os.environ.get("WEATHERAPI_KEY") or os.environ.get("OPENWEATHER_API_KEY", "")
WEATHERAPI_BASE = "https://api.weatherapi.com/v1"


def _label(key):
    return key.replace("_", " ").title()


def _icon_url(condition):
    icon = (condition or {}).get("icon", "")
    if not icon:
        return None
    if icon.startswith("//"):
        return f"https:{icon}"
    return icon


def weatherapi_get(endpoint, **params):
    params["key"] = API_KEY
    url = f"{WEATHERAPI_BASE}/{endpoint}"
    response = requests.get(url, params=params, timeout=10)
    data = response.json()
    if response.status_code != 200 or data.get("error"):
        message = data.get("error", {}).get("message", "WeatherAPI request failed.")
        return None, message
    return data, None


def build_sun_times(astro, last_updated, date_str=None, tz_id=None):
    sunrise = astro.get("sunrise", "N/A")
    sunset = astro.get("sunset", "N/A")

    def timestamp(time_str):
        if not date_str or time_str == "N/A":
            return time_str
        return f"{date_str} {time_str}"

    result = {
        "sunrise": sunrise,
        "sunset": sunset,
        "sunrise_at": timestamp(sunrise),
        "sunset_at": timestamp(sunset),
        "updated": last_updated or "N/A",
        "source": "WeatherAPI",
    }
    if tz_id:
        result["timezone"] = tz_id
    return result


def parse_current_weather(data):
    location = data["location"]
    current = data["current"]
    condition = current["condition"]
    today = data["forecast"]["forecastday"][0]
    astro = today["astro"]

    location_rows = [
        ("City", location.get("name", "N/A")),
        ("Region", location.get("region", "N/A")),
        ("Country", location.get("country", "N/A")),
        ("Latitude", location.get("lat", "N/A")),
        ("Longitude", location.get("lon", "N/A")),
        ("Timezone", location.get("tz_id", "N/A")),
        ("Local time", location.get("localtime", "N/A")),
    ]

    condition_rows = [
        ("Condition", condition.get("text", "N/A")),
        ("Condition code", condition.get("code", "N/A")),
        ("Is day", "Yes" if current.get("is_day") else "No"),
    ]

    temp_rows = [
        ("Temperature", f"{current.get('temp_c', 'N/A')} °C"),
        ("Feels like", f"{current.get('feelslike_c', 'N/A')} °C"),
        ("Wind chill", f"{current.get('windchill_c', 'N/A')} °C"),
        ("Heat index", f"{current.get('heatindex_c', 'N/A')} °C"),
    ]

    atmosphere_rows = [
        ("Humidity", f"{current.get('humidity', 'N/A')}%"),
        ("Cloud cover", f"{current.get('cloud', 'N/A')}%"),
        ("Pressure", f"{current.get('pressure_mb', 'N/A')} mb"),
        ("Precipitation", f"{current.get('precip_mm', 'N/A')} mm"),
        ("Visibility", f"{current.get('vis_km', 'N/A')} km"),
        ("UV index", current.get("uv", "N/A")),
    ]

    wind_rows = [
        ("Wind speed", f"{current.get('wind_kph', 'N/A')} km/h"),
        ("Wind direction", f"{current.get('wind_dir', 'N/A')} ({current.get('wind_degree', 'N/A')}°)"),
        ("Gust", f"{current.get('gust_kph', 'N/A')} km/h"),
    ]

    sun_times = build_sun_times(
        astro,
        current.get("last_updated"),
        today["date"],
        location.get("tz_id"),
    )
    sun_rows = [
        ("Sunrise", sun_times["sunrise_at"]),
        ("Sunset", sun_times["sunset_at"]),
        ("Last updated", sun_times["updated"]),
        ("Moon phase", astro.get("moon_phase", "N/A")),
        ("Moon illumination", f"{astro.get('moon_illumination', 'N/A')}%"),
    ]

    meta_rows = [
        ("Data provider", "WeatherAPI.com"),
        ("Last updated epoch", current.get("last_updated_epoch", "N/A")),
    ]

    return {
        "icon_url": _icon_url(condition),
        "title": f"{location.get('name', '')}, {location.get('country', '')}",
        "sun_times": sun_times,
        "sections": [
            ("Location", location_rows),
            ("Conditions", condition_rows),
            ("Temperature", temp_rows),
            ("Atmosphere", atmosphere_rows),
            ("Wind", wind_rows),
            ("Sun and time", sun_rows),
            ("API metadata", meta_rows),
        ],
    }


def yesterday_date_for_location(location):
    localtime = (location or {}).get("localtime", "")
    if localtime:
        try:
            local_dt = datetime.strptime(localtime[:10], "%Y-%m-%d")
            return (local_dt - timedelta(days=1)).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")


def fetch_yesterday_weather(city, location):
    dt = yesterday_date_for_location(location)
    history_data, hist_error = weatherapi_get("history.json", q=city, dt=dt)
    if history_data:
        return parse_yesterday_weather(history_data), None
    return None, hist_error


def parse_yesterday_weather(data):
    day_entry = data["forecast"]["forecastday"][0]
    day = day_entry["day"]
    condition = day.get("condition", {})
    astro = day_entry.get("astro", {})
    date_obj = datetime.strptime(day_entry["date"], "%Y-%m-%d")
    hours = day_entry.get("hour", [])

    sun = build_sun_times(astro, None, day_entry["date"])
    return {
        "date": date_obj.strftime("%A, %b %d"),
        "icon_url": _icon_url(condition),
        "temp_high": day.get("maxtemp_c", "N/A"),
        "temp_low": day.get("mintemp_c", "N/A"),
        "temp_avg": day.get("avgtemp_c", "N/A"),
        "description": condition.get("text", "N/A"),
        "humidity": day.get("avghumidity", "N/A"),
        "wind": day.get("maxwind_kph", "N/A"),
        "precip": day.get("totalprecip_mm", "N/A"),
        "sunrise": sun["sunrise"],
        "sunset": sun["sunset"],
        "sunrise_at": sun["sunrise_at"],
        "sunset_at": sun["sunset_at"],
        "slots": [parse_hour_slot(hour) for hour in hours],
    }


def _remaining_hours_today(hours, localtime_str):
    if not hours:
        return hours
    if not localtime_str or len(localtime_str) < 13:
        return hours
    try:
        now = datetime.strptime(localtime_str[:13], "%Y-%m-%d %H")
    except ValueError:
        return hours

    upcoming = []
    for hour in hours:
        time_str = hour.get("time", "")
        if len(time_str) < 13:
            upcoming.append(hour)
            continue
        try:
            hour_dt = datetime.strptime(time_str[:13], "%Y-%m-%d %H")
            if hour_dt >= now:
                upcoming.append(hour)
        except ValueError:
            upcoming.append(hour)
    return upcoming or hours


def parse_hour_slot(hour):
    condition = hour["condition"]
    rows = [
        ("Time", hour.get("time", "N/A")),
        ("Temperature", f"{hour.get('temp_c', 'N/A')} °C"),
        ("Feels like", f"{hour.get('feelslike_c', 'N/A')} °C"),
        ("Condition", condition.get("text", "N/A")),
        ("Humidity", f"{hour.get('humidity', 'N/A')}%"),
        ("Cloud", f"{hour.get('cloud', 'N/A')}%"),
        ("Wind", f"{hour.get('wind_kph', 'N/A')} km/h {hour.get('wind_dir', '')}"),
        ("Precipitation", f"{hour.get('precip_mm', 'N/A')} mm"),
        ("Rain chance", f"{hour.get('chance_of_rain', 'N/A')}%"),
        ("Visibility", f"{hour.get('vis_km', 'N/A')} km"),
        ("UV", hour.get("uv", "N/A")),
    ]
    return {
        "rows": rows,
        "icon_url": _icon_url(condition),
        "time": hour.get("time", ""),
    }


def parse_day_summary(day_entry, label, tz_id):
    day = day_entry["day"]
    astro = day_entry.get("astro", {})
    date_obj = datetime.strptime(day_entry["date"], "%Y-%m-%d")
    sun = build_sun_times(astro, None, day_entry["date"], tz_id)

    return {
        "label": label,
        "date": date_obj.strftime("%A, %b %d"),
        "icon_url": _icon_url(day.get("condition", {})),
        "temp_high": day.get("maxtemp_c", "N/A"),
        "temp_low": day.get("mintemp_c", "N/A"),
        "description": day.get("condition", {}).get("text", "N/A"),
        "humidity": day.get("avghumidity", "N/A"),
        "wind": day.get("maxwind_kph", "N/A"),
        "sunrise_at": sun["sunrise_at"],
        "sunset_at": sun["sunset_at"],
    }


def parse_forecast_weather(data):
    location = data["location"]
    tz_id = location.get("tz_id")
    forecast_days = data["forecast"]["forecastday"]
    if not forecast_days:
        return None

    today_entry = forecast_days[0]
    today_hours = _remaining_hours_today(
        today_entry.get("hour", []), location.get("localtime")
    )
    today_slots = [parse_hour_slot(hour) for hour in today_hours]

    tomorrow_entry = forecast_days[1] if len(forecast_days) > 1 else forecast_days[0]
    tomorrow_day = tomorrow_entry["day"]
    tomorrow_date = datetime.strptime(tomorrow_entry["date"], "%Y-%m-%d")
    astro = tomorrow_entry.get("astro", {})

    tomorrow_hours = tomorrow_entry.get("hour", [])
    slots = [parse_hour_slot(hour) for hour in tomorrow_hours]

    def day_label(i, date_str):
        if i == 0:
            return "Today"
        if i == 1:
            return "Tomorrow"
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%a")

    days = [
        parse_day_summary(day_entry, day_label(i, day_entry["date"]), tz_id)
        for i, day_entry in enumerate(forecast_days)
    ]

    city_rows = [
        ("City", location.get("name", "N/A")),
        ("Country", location.get("country", "N/A")),
        ("Timezone", tz_id or "N/A"),
        ("Local time", location.get("localtime", "N/A")),
    ]

    sun_times = build_sun_times(
        astro,
        data["current"].get("last_updated"),
        tomorrow_entry["date"],
        tz_id,
    )

    return {
        "date": tomorrow_date.strftime("%A, %b %d"),
        "sun_times": sun_times,
        "days": days,
        "summary": {
            "temp_high": tomorrow_day.get("maxtemp_c", "N/A"),
            "temp_low": tomorrow_day.get("mintemp_c", "N/A"),
            "description": tomorrow_day.get("condition", {}).get("text", "N/A"),
            "humidity": tomorrow_day.get("avghumidity", "N/A"),
            "wind": tomorrow_day.get("maxwind_kph", "N/A"),
        },
        "city_rows": city_rows,
        "today_slots": today_slots,
        "slots": slots,
    }


@app.route("/")
def welcome():
    return render_template("welcome.html")


def _sections_to_json(sections):
    return [[title, list(rows)] for title, rows in sections]


def _sections_from_json(sections):
    return [(title, rows) for title, rows in sections]


def _compact_slots(slots):
    compact = []
    for slot in slots:
        temp = next((value for label, value in slot["rows"] if label == "Temperature"), "N/A")
        condition = next((value for label, value in slot["rows"] if label == "Condition"), "N/A")
        compact.append(
            {
                "time": slot["time"],
                "temp": temp,
                "condition": condition,
                "icon_url": slot.get("icon_url"),
            }
        )
    return compact


def _value_from_sections(sections, label):
    for _title, rows in sections:
        for row_label, value in rows:
            if row_label == label:
                return value
    return "N/A"


def _normalize_sun_times(st, date_str=None):
    if not st:
        return st
    if st.get("sunrise_at") and st.get("sunrise_at") != "N/A":
        return st
    astro = {"sunrise": st.get("sunrise", "N/A"), "sunset": st.get("sunset", "N/A")}
    return build_sun_times(astro, st.get("updated"), date_str, st.get("timezone"))


def _compact_weather_for_session(weather):
    sections = weather["sections"]
    return {
        "title": weather["title"],
        "icon_url": weather["icon_url"],
        "sun_times": weather["sun_times"],
        "sections": _sections_to_json(sections),
        "temperature": _value_from_sections(sections, "Temperature"),
        "condition": _value_from_sections(sections, "Condition"),
        "humidity": _value_from_sections(sections, "Humidity"),
        "wind": _value_from_sections(sections, "Wind speed"),
    }


def _compact_hour_for_ai(hour):
    condition = hour.get("condition") or {}
    time_raw = hour.get("time", "")
    time_short = time_raw.split(" ")[-1] if " " in time_raw else time_raw
    return {
        "time": time_short,
        "temp_c": hour.get("temp_c"),
        "feelslike_c": hour.get("feelslike_c"),
        "condition": condition.get("text"),
        "humidity": hour.get("humidity"),
        "wind_kph": hour.get("wind_kph"),
        "wind_dir": hour.get("wind_dir"),
        "chance_of_rain": hour.get("chance_of_rain"),
        "precip_mm": hour.get("precip_mm"),
        "cloud": hour.get("cloud"),
        "uv": hour.get("uv"),
        "vis_km": hour.get("vis_km"),
    }


def _day_snapshot(day_entry):
    if not day_entry:
        return None
    day = day_entry["day"]
    astro = day_entry.get("astro", {})
    condition = day.get("condition") or {}
    return {
        "date": day_entry.get("date"),
        "condition": condition.get("text"),
        "high_c": day.get("maxtemp_c"),
        "low_c": day.get("mintemp_c"),
        "avg_temp_c": day.get("avgtemp_c"),
        "avg_humidity": day.get("avghumidity"),
        "max_wind_kph": day.get("maxwind_kph"),
        "total_precip_mm": day.get("totalprecip_mm"),
        "sunrise": astro.get("sunrise"),
        "sunset": astro.get("sunset"),
        "moon_phase": astro.get("moon_phase"),
    }


def _format_hour_label(time_raw):
    if not time_raw:
        return ""
    try:
        if " " in time_raw:
            dt = datetime.strptime(time_raw[:16], "%Y-%m-%d %H:%M")
        else:
            dt = datetime.strptime(time_raw[:5], "%H:%M")
        h12 = dt.hour % 12 or 12
        suffix = "AM" if dt.hour < 12 else "PM"
        return f"{h12} {suffix}"
    except ValueError:
        return time_raw.split()[-1] if " " in time_raw else time_raw


def _weather_theme(condition_text, is_day):
    c = (condition_text or "").lower()
    if not is_day:
        return "night"
    if any(w in c for w in ("thunder", "storm", "rain", "drizzle", "shower")):
        return "rainy"
    if any(w in c for w in ("clear", "sunny")):
        return "sunny"
    if "cloud" in c or "overcast" in c or "mist" in c or "fog" in c:
        return "cloudy"
    return "cloudy"


def _outdoor_comfort(temp, rain, uv, wind):
    try:
        t, r, u, w = float(temp), float(rain), float(uv), float(wind)
    except (TypeError, ValueError):
        return "Fair"
    if r >= 55:
        return "Stay in"
    if u >= 8 or t >= 36:
        return "Harsh sun"
    if w >= 40:
        return "Windy"
    if 20 <= t <= 28 and r < 30:
        return "Ideal outside"
    if t < 8:
        return "Cold"
    return "Comfortable"


def _air_quality_label(aqi):
    if not aqi:
        return "—", "Unknown"
    index = aqi.get("us-epa-index")
    labels = {
        1: ("Good", "healthy"),
        2: ("Fair", "acceptable"),
        3: ("Moderate", "sensitive groups"),
        4: ("Poor", "limit outdoor exertion"),
        5: ("Very poor", "stay indoors if possible"),
        6: ("Hazardous", "avoid outdoor activity"),
    }
    if index in labels:
        return labels[index]
    return "—", "Unknown"


def _build_display(forecast_data, chart_data, summary=None):
    current = forecast_data.get("current", {})
    location = forecast_data.get("location", {})
    condition = current.get("condition") or {}
    cond_text = condition.get("text", "—")
    is_day = current.get("is_day", 1)

    temp = current.get("temp_c")
    feels = current.get("feelslike_c", temp)
    uv = current.get("uv", "—")
    wind = current.get("wind_kph", 0)
    humidity = current.get("humidity", "—")

    max_rain = 0
    if chart_data and chart_data.get("hours"):
        max_rain = max((h.get("rain") or 0 for h in chart_data["hours"]), default=0)

    country = location.get("country", "")
    name = location.get("name", "")
    location_label = f"{name}, {country}" if country else name

    forecast_days = forecast_data.get("forecast", {}).get("forecastday", [])
    astro = forecast_days[0].get("astro", {}) if forecast_days else {}
    aqi = current.get("air_quality") or {}
    aq_value, aq_desc = _air_quality_label(aqi)

    ai_tip = ""
    if isinstance(summary, dict):
        ai_tip = summary.get("alert") or summary.get("current") or ""

    highlights = []
    if chart_data:
        if chart_data.get("highlights", {}).get("temperature"):
            highlights.append(chart_data["highlights"]["temperature"])
        if chart_data.get("highlights", {}).get("rain"):
            highlights.append(chart_data["highlights"]["rain"])

    return {
        "temp": temp,
        "feels_like": feels,
        "condition": cond_text,
        "icon_url": _icon_url(condition),
        "location_label": location_label,
        "theme": _weather_theme(cond_text, is_day),
        "humidity": humidity,
        "sunrise": astro.get("sunrise", "—"),
        "sunset": astro.get("sunset", "—"),
        "air_quality": aq_value,
        "air_quality_desc": aq_desc,
        "ai_tip": ai_tip,
        "highlights": highlights,
        "insights": [
            {"label": "Rain", "value": f"{int(max_rain)}%", "icon": "cloud-rain"},
            {"label": "UV Index", "value": str(uv), "icon": "sun"},
            {"label": "Wind", "value": f"{int(wind)} km/h", "icon": "wind"},
            {"label": "Humidity", "value": f"{humidity}%", "icon": "droplets"},
        ],
    }


def _build_chart_data(forecast_data):
    location = forecast_data.get("location", {})
    forecast_days = forecast_data.get("forecast", {}).get("forecastday", [])
    if not forecast_days:
        return None

    today_entry = forecast_days[0]
    tomorrow_entry = forecast_days[1] if len(forecast_days) > 1 else None
    today_hours = _remaining_hours_today(
        today_entry.get("hour", []), location.get("localtime")
    )
    tomorrow_hours = tomorrow_entry.get("hour", []) if tomorrow_entry else []
    combined = (today_hours + tomorrow_hours)[:12]

    hours = []
    for hour in combined:
        condition = hour.get("condition") or {}
        hours.append(
            {
                "time": _format_hour_label(hour.get("time", "")),
                "temp": hour.get("temp_c"),
                "rain": hour.get("chance_of_rain", 0),
                "wind": hour.get("wind_kph", 0),
                "condition": condition.get("text", ""),
                "icon_url": _icon_url(condition),
            }
        )

    if not hours:
        return None

    highlights = {"temperature": "", "rain": "", "wind": ""}
    peak = {"temp": 0, "rain": 0, "wind": 0}

    temp_vals = [(i, h["temp"]) for i, h in enumerate(hours) if h["temp"] is not None]
    if temp_vals:
        peak["temp"] = max(temp_vals, key=lambda x: x[1])[0]
        peak_time = hours[peak["temp"]]["time"]
        highlights["temperature"] = f"Peak heat at {peak_time}"
        first_temp = temp_vals[0][1]
        last_temp = temp_vals[-1][1]
        if len(temp_vals) >= 3 and last_temp < first_temp - 2:
            highlights["temperature"] = f"Peak heat at {peak_time} · cooler evening ahead"

    rain_vals = [(i, h["rain"]) for i, h in enumerate(hours) if h["rain"] is not None]
    near_rain = [h["rain"] for h in hours[:4] if h.get("rain") is not None]
    near_max = max(near_rain) if near_rain else 0
    if rain_vals:
        peak["rain"] = max(rain_vals, key=lambda x: x[1])[0]
        max_rain = hours[peak["rain"]]["rain"]
        if near_max >= 55:
            highlights["rain"] = f"Rain likely around {hours[peak['rain']]['time']}"
        elif near_max >= 35:
            highlights["rain"] = f"Showers possible near {hours[min(peak['rain'], 3)]['time']}"
        elif max_rain >= 40 and peak["rain"] >= 4:
            highlights["rain"] = f"Chance of showers around {hours[peak['rain']]['time']}"

    wind_vals = [(i, h["wind"]) for i, h in enumerate(hours) if h["wind"] is not None]
    if wind_vals:
        peak["wind"] = max(wind_vals, key=lambda x: x[1])[0]
        if hours[peak["wind"]]["wind"] >= 20:
            highlights["wind"] = f"Windiest around {hours[peak['wind']]['time']}"

    return {"hours": hours, "highlights": highlights, "peak": peak}


def _build_ai_context(forecast_data, yesterday, city):
    location = forecast_data["location"]
    current = forecast_data["current"]
    condition = current.get("condition") or {}
    forecast_days = forecast_data["forecast"]["forecastday"]
    today_entry = forecast_days[0] if forecast_days else {}
    tomorrow_entry = forecast_days[1] if len(forecast_days) > 1 else None

    today_hours = _remaining_hours_today(
        today_entry.get("hour", []), location.get("localtime")
    )
    tomorrow_hours = tomorrow_entry.get("hour", []) if tomorrow_entry else []

    ctx = {
        "location": {
            "city": city or location.get("name"),
            "region": location.get("region"),
            "country": location.get("country"),
            "localtime": location.get("localtime"),
            "timezone": location.get("tz_id"),
        },
        "current": {
            "temp_c": current.get("temp_c"),
            "feelslike_c": current.get("feelslike_c"),
            "condition": condition.get("text"),
            "humidity": current.get("humidity"),
            "wind_kph": current.get("wind_kph"),
            "wind_dir": current.get("wind_dir"),
            "gust_kph": current.get("gust_kph"),
            "pressure_mb": current.get("pressure_mb"),
            "precip_mm": current.get("precip_mm"),
            "cloud": current.get("cloud"),
            "visibility_km": current.get("vis_km"),
            "uv": current.get("uv"),
            "is_day": current.get("is_day"),
        },
        "today": _day_snapshot(today_entry),
        "tomorrow": _day_snapshot(tomorrow_entry),
        "hourly_today": [_compact_hour_for_ai(h) for h in today_hours[:12]],
        "hourly_tomorrow": [_compact_hour_for_ai(h) for h in tomorrow_hours[::3][:8]],
    }

    if yesterday:
        ctx["yesterday"] = {
            "date": yesterday.get("date"),
            "description": yesterday.get("description"),
            "high_c": yesterday.get("temp_high"),
            "low_c": yesterday.get("temp_low"),
            "avg_c": yesterday.get("temp_avg"),
            "humidity": yesterday.get("humidity"),
            "wind_kph": yesterday.get("wind"),
            "precip_mm": yesterday.get("precip"),
            "sunrise": yesterday.get("sunrise_at") or yesterday.get("sunrise"),
            "sunset": yesterday.get("sunset_at") or yesterday.get("sunset"),
        }

    return ctx


def _map_location_from_data(forecast_data, city=""):
    loc = forecast_data.get("location", {})
    try:
        lat = float(loc["lat"])
        lon = float(loc["lon"])
    except (TypeError, ValueError, KeyError):
        return None
    name = loc.get("name") or city
    country = loc.get("country", "")
    label = f"{name}, {country}" if country else name
    return {"lat": lat, "lon": lon, "label": label, "zoom": 10}


def _save_results(
    city,
    weather,
    yesterday,
    forecast,
    sun_times,
    error,
    summary=None,
    map_location=None,
    chart_data=None,
    display=None,
):
    session["weather_results"] = {
        "city": city,
        "summary": summary,
        "map": map_location,
        "chart_data": chart_data,
        "display": display,
        "weather": _compact_weather_for_session(weather) if weather else None,
        "yesterday": {
            "date": yesterday["date"],
            "icon_url": yesterday.get("icon_url"),
            "temp_high": yesterday["temp_high"],
            "temp_low": yesterday["temp_low"],
            "temp_avg": yesterday.get("temp_avg"),
            "description": yesterday["description"],
            "humidity": yesterday["humidity"],
            "wind": yesterday["wind"],
            "precip": yesterday.get("precip"),
            "sunrise": yesterday.get("sunrise"),
            "sunset": yesterday.get("sunset"),
            "sunrise_at": yesterday.get("sunrise_at"),
            "sunset_at": yesterday.get("sunset_at"),
            "slots": _compact_slots(yesterday.get("slots", []))[::3],
        } if yesterday else None,
        "forecast": {
            "date": forecast["date"],
            "summary": forecast["summary"],
            "sun_times": forecast.get("sun_times"),
            "days": forecast.get("days", []),
            "today_slots": _compact_slots(forecast.get("today_slots", []))[::3],
            "slots": _compact_slots(forecast.get("slots", []))[::3],
        } if forecast else None,
        "sun_times": sun_times,
        "error": error,
    }


def _load_results():
    data = session.get("weather_results")
    if not data:
        return None, None, None, None, None, "", None, None, None, None

    weather = None
    if data.get("weather"):
        stored = data["weather"]
        if stored.get("sections"):
            weather = {
                "title": stored["title"],
                "icon_url": stored["icon_url"],
                "sections": _sections_from_json(stored["sections"]),
                "sun_times": stored["sun_times"],
            }
        else:
            weather = dict(stored)

    forecast = data.get("forecast")
    sun_times = _normalize_sun_times(data.get("sun_times"))
    if weather:
        weather["sun_times"] = _normalize_sun_times(weather.get("sun_times"))
    return (
        weather,
        data.get("yesterday"),
        forecast,
        sun_times,
        data.get("error"),
        data.get("city", ""),
        data.get("summary"),
        data.get("map"),
        data.get("chart_data"),
        data.get("display"),
    )


def _query_from_request():
    city = request.form.get("city", "").strip()
    lat = request.form.get("lat", "").strip()
    lon = request.form.get("lon", "").strip()
    detect_mode = request.form.get("detect_mode", "").strip()

    if lat and lon:
        try:
            float(lat)
            float(lon)
            return f"{lat},{lon}", city
        except ValueError:
            return None, city
    if detect_mode == "ip":
        forwarded = request.headers.get("X-Forwarded-For", "")
        client_ip = forwarded.split(",")[0].strip() if forwarded else request.remote_addr
        if client_ip and client_ip not in ("127.0.0.1", "::1"):
            return client_ip, ""
        return "auto:ip", ""
    if city:
        return city, city
    return None, city


def _fetch_weather_bundle(query, city_hint=""):
    if not API_KEY:
        return None, (
            "No API key configured. Copy .env.example to .env and set WEATHERAPI_KEY."
        )

    forecast_data, api_error = weatherapi_get(
        "forecast.json", q=query, days=7, aqi="yes", alerts="no"
    )
    if api_error:
        return None, api_error

    location = forecast_data["location"]
    city = city_hint or location.get("name", "") or query

    weather = parse_current_weather(forecast_data)
    sun_times = weather["sun_times"]
    forecast = parse_forecast_weather(forecast_data)
    yesterday, _hist_error = fetch_yesterday_weather(city, location)
    ai_context = _build_ai_context(forecast_data, yesterday, city)
    ai_summary = generate_weather_summary(ai_context)
    map_location = _map_location_from_data(forecast_data, city)
    chart_data = _build_chart_data(forecast_data)
    if isinstance(ai_summary, dict):
        ai_summary = sanitize_weather_brief(
            ai_summary, forecast_data, chart_data, weather
        )
    display = _build_display(forecast_data, chart_data, ai_summary)

    return {
        "weather": weather,
        "yesterday": yesterday,
        "forecast": forecast,
        "sun_times": sun_times,
        "city": city,
        "summary": ai_summary,
        "map_location": map_location,
        "chart_data": chart_data,
        "display": display,
    }, None


def _render_index(**context):
    defaults = {
        "weather": None,
        "yesterday": None,
        "forecast": None,
        "sun_times": None,
        "error": None,
        "city": "",
        "summary": None,
        "map_location": None,
        "chart_data": None,
        "display": None,
        "auto_locate": False,
    }
    defaults.update(context)
    return render_template("index.html", **defaults)


@app.route("/app", methods=["GET", "POST"])
def weather_home():
    if request.method == "POST":
        session.pop("weather_results", None)
        query, city_hint = _query_from_request()

        if not query:
            return _render_index(
                error="Please enter a city name or use your location.",
                city=city_hint,
            )

        bundle, err = _fetch_weather_bundle(query, city_hint)
        if err:
            return _render_index(error=err, city=city_hint)

        _save_results(
            bundle["city"],
            bundle["weather"],
            bundle["yesterday"],
            bundle["forecast"],
            bundle["sun_times"],
            None,
            bundle["summary"],
            bundle["map_location"],
            bundle.get("chart_data"),
            bundle.get("display"),
        )
        return _render_index(error=None, **bundle)

    (
        weather,
        yesterday,
        forecast,
        sun_times,
        error,
        city,
        summary,
        map_location,
        chart_data,
        display,
    ) = _load_results()
    if weather and not sun_times:
        sun_times = weather.get("sun_times")

    if isinstance(summary, dict) and chart_data:
        summary = sanitize_weather_brief(summary, None, chart_data, weather)
        if display:
            display = {**display, "ai_tip": summary.get("alert", display.get("ai_tip", ""))}

    auto_locate = not (weather or forecast or yesterday or summary)
    return _render_index(
        weather=weather,
        yesterday=yesterday,
        forecast=forecast,
        sun_times=sun_times,
        error=error,
        city=city,
        summary=summary,
        map_location=map_location,
        chart_data=chart_data,
        display=display,
        auto_locate=auto_locate,
    )


if __name__ == "__main__":
    print("Run the desktop app with: python desktop.py")
