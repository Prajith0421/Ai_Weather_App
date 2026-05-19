# AI Weather Assistant

I wanted a weather app that actually *talks to you* — not one that dumps a wall of numbers and leaves you figuring out what to wear. What does the weather genuinely feel like right now? What's the one thing that matters today? What should I actually do? So I built a Flask web app powered by Google Gemini that pulls live data from WeatherAPI and turns it into a concise, human-sounding daily briefing. The pipeline is: location input → live weather fetch → AI summary generation → rendered dashboard with charts.

---

## What It Does

The app answers four questions every time you search:

- **What does it feel like right now?** — not just a number, but condition, feels-like temperature, and whether it's a day or night reading
- **What's the one thing to know?** — the single most important alert (rain incoming, UV spike, storm warning), never exaggerated
- **What should I do?** — a practical clothing or activity recommendation matched to the actual conditions
- **How does tomorrow compare?** — a one-line comparison so you can plan ahead

Everything runs through a carefully prompted Gemini model trained to sound like a smart assistant, not a weather report. Responses are capped at 60–100 words and filtered to only mention what genuinely affects the user.

---

## What the App Is Not

Worth being upfront about. The AI summary is only as good as the WeatherAPI data it receives — if the underlying forecast is wrong for your area, the Gemini response will confidently reflect that wrong forecast. A few specific limits worth knowing:

- The AI is explicitly instructed **not** to mention humidity breakdowns, visibility reports, cloud percentages, pressure data, or wind direction details — these are filtered out by the system prompt, not missing from the data.
- Yesterday's weather is fetched separately via a second API call and used only for context in the AI prompt; it doesn't appear as a raw data section in the UI.
- Geolocation via browser (the "Use My Location" button) depends on the user granting permission and on the browser's accuracy — it falls back gracefully to a manual city search if denied.
- The desktop launcher (`desktop.py`) opens the app in a native PySide6 window. It spins up the Flask server on a random free port on localhost — it is **not** a packaged Electron-style app, and closing the window stops the server.

---

## Key Features

**Live weather data** pulled from WeatherAPI covers current conditions, a 3-day forecast, hourly breakdown, astronomy data (sunrise, sunset, moon phase), and air quality index — all parsed into structured sections rendered in the UI.

**AI briefing via Google Gemini** generates a premium-tone summary in a fixed four-part format: current snapshot, main alert, what to do, tomorrow comparison. The system prompt actively filters out robotic phrasing and generic advice.

**Interactive charts** (built in vanilla JS) visualise hourly temperature curves and precipitation probability across the forecast window directly in the browser.

**Outdoor comfort score** is computed server-side from temperature, rain probability, UV index, and wind speed — a single synthesised signal rather than four separate numbers to interpret.

**Dual launch modes** — run as a standard Flask web app in any browser, or launch via `desktop.py` for a frameless native window using PySide6 + QtWebEngine (no browser tab required).

**Session caching** stores the last weather result in the Flask session so navigating back to the page doesn't burn an extra API call.

---

## Tech Stack

- Python 3.x
- Flask
- WeatherAPI.com (weather data)
- Google Gemini (`google-genai`) — AI briefing
- PySide6 + QtWebEngine — desktop launcher
- Vanilla JS (charts, geolocation, typewriter effect)
- CSS (premium layout, responsive)
- python-dotenv

---

## How to Run

```bash
# 1. Clone and set up a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Add your API keys
cp .env.example .env
# Edit .env and fill in:
#   WEATHERAPI_KEY   → https://www.weatherapi.com/
#   GEMINI_API_KEY   → https://aistudio.google.com/
#   SECRET_KEY       → any random string

# 3a. Run as a web app (opens in your browser)
python app.py

# 3b. Run as a desktop app (native window, no browser needed)
python desktop.py
```

On Windows you can also double-click `run_app.bat` to launch directly.

---

## Project Structure

```
wappfinal/
├── app.py                     # Flask app — routes, weather parsing, session logic
├── desktop.py                 # PySide6 launcher — wraps Flask in a native window
├── requirements.txt
├── run_app.bat                # Windows one-click launcher
├── .env.example               # API key template
├── services/
│   └── ai_service.py          # Gemini integration + system prompt + response sanitiser
├── static/
│   ├── app.js                 # Core UI interactions
│   ├── location.js            # Browser geolocation handler
│   ├── weather-charts.js      # Hourly temperature + rain charts
│   ├── typewriter.js          # AI briefing typewriter animation
│   ├── premium.css            # Main stylesheet
│   ├── layout.css             # Structural layout
│   └── desktop-stable.css     # Overrides for the desktop launcher window
└── templates/
    └── index.html             # Single-page Jinja2 template
```

---

## What I Learned

The hardest part wasn't the weather data or the charts — it was the AI prompt. Early versions of the Gemini briefing would confidently warn about "heavy storms" when the data showed a 20% chance of light showers three days out, or pad the word count with humidity breakdowns nobody asked for. Getting the system prompt tight enough to stay accurate under different weather conditions — sunny, stormy, ambiguous — without becoming robotic took more iteration than the rest of the app combined.

The outdoor comfort score was the feature that surprised me most in practice. Reducing temperature, UV, wind, and rain probability to a single signal felt reductive on paper, but it's actually the thing people glance at first when the page loads. A synthesised number beats four separate numbers when the goal is a quick decision.

If I were doing this again, two things would be worth the effort: adding a proper weather alert layer (WeatherAPI returns alerts for severe events but the current UI surfaces them only through the AI text), and building a light/dark theme toggle — the premium CSS is written for dark mode and the desktop launcher in particular looks mismatched on systems with a light theme set.
