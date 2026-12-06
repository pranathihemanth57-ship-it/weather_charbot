import sqlite3
import os
from functools import wraps
from flask import session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Flask, render_template, request, jsonify
import requests
import re

app = Flask(__name__)
app.secret_key = os.environ.get(
    "SECRET_KEY", "skybot-development-secret-change-this"
)

DATABASE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "users.db"
)

def init_db():
    with sqlite3.connect(DATABASE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Please login first."}), 401
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"


def extract_location(question):
    q = question.strip()

    patterns = [
        r"\b(?:in|at|for|near|of)\s+(.+?)(?:\?|$)",
        r"\bweather\s+(.+?)(?:\?|$)"
    ]

    for pattern in patterns:
        match = re.search(pattern, q, re.IGNORECASE)
        if match:
            location = match.group(1).strip()
            location = re.sub(
                r"\b(today|tomorrow|now|currently|this week|next week)\b",
                "", location, flags=re.IGNORECASE
            ).strip(" ?,")
            if location:
                return location

    # Also accept a location typed by itself.
    cleaned = re.sub(
        r"\b(what is|what's|tell me|weather|temperature|forecast|"
        r"today|tomorrow|please|now|the|in|at|for)\b",
        "", q, flags=re.IGNORECASE
    )
    return cleaned.strip(" ?,") 


def get_weather_code(code):
    codes = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Depositing rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        71: "Slight snow",
        73: "Moderate snow",
        75: "Heavy snow",
        80: "Rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        95: "Thunderstorm",
        96: "Thunderstorm with hail",
        99: "Severe thunderstorm with hail"
    }
    return codes.get(code, "Weather conditions unavailable")


def get_weather(location):
    geo_response = requests.get(
        GEO_URL,
        params={"name": location, "count": 1, "language": "en"},
        timeout=15
    )
    geo_response.raise_for_status()

    places = geo_response.json().get("results", [])

    if not places:
        raise ValueError("Location not found. Please enter a valid city or country.")

    place = places[0]

    params = {
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "current": (
            "temperature_2m,relative_humidity_2m,"
            "apparent_temperature,precipitation,rain,"
            "weather_code,wind_speed_10m,wind_direction_10m,"
            "pressure_msl,cloud_cover"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_sum,precipitation_probability_max,"
            "wind_speed_10m_max,sunrise,sunset,uv_index_max"
        ),
        "timezone": "auto",
        "forecast_days": 7
    }

    response = requests.get(
        WEATHER_URL, params=params, timeout=20
    )
    response.raise_for_status()
    data = response.json()

    return {
        "place": place,
        "current": data["current"],
        "daily": data["daily"]
    }
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            return render_template(
                "register.html",
                error="Please fill all fields."
            )

        if len(password) < 8:
            return render_template(
                "register.html",
                error="Password must contain at least 8 characters."
            )

        hashed_password = generate_password_hash(password)

        try:
            with sqlite3.connect(DATABASE) as conn:
                conn.execute(
                    "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                    (name, email, hashed_password)
                )

            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            return render_template(
                "register.html",
                error="Email already registered. Please login."
            )

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with sqlite3.connect(DATABASE) as conn:
            conn.row_factory = sqlite3.Row
            user = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,)
            ).fetchone()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]

            return redirect(url_for("home"))

        return render_template(
            "login.html",
            error="Invalid email or password."
        )

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def home():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
@login_required
def chat():
    try:
        question = request.json.get("question", "").strip()

        if not question:
            return jsonify({"error": "Please type a weather question."}), 400

        location = extract_location(question)

        if not location:
            return jsonify({
                "error": "Please include a city, state or country."
            }), 400

        weather = get_weather(location)

        place = weather["place"]
        current = weather["current"]
        daily = weather["daily"]

        name = place["name"]
        country = place.get("country", "")
        state = place.get("admin1", "")

        temperature = current["temperature_2m"]
        feels = current["apparent_temperature"]
        humidity = current["relative_humidity_2m"]
        wind = current["wind_speed_10m"]
        rain = current["rain"]
        pressure = current["pressure_msl"]
        clouds = current["cloud_cover"]
        condition = get_weather_code(current["weather_code"])

        q = question.lower()

        if any(x in q for x in ["tomorrow", "next day"]):
            i = 1
            answer = (
                f"Tomorrow in {name}: "
                f"{daily['temperature_2m_min'][i]}°C to "
                f"{daily['temperature_2m_max'][i]}°C. "
                f"Condition: {get_weather_code(daily['weather_code'][i])}. "
                f"Rain probability: "
                f"{daily['precipitation_probability_max'][i]}%."
            )

        elif any(x in q for x in ["forecast", "next 7", "this week"]):
            lines = []
            for i, date in enumerate(daily["time"]):
                lines.append(
                    f"{date}: {get_weather_code(daily['weather_code'][i])}, "
                    f"{daily['temperature_2m_min'][i]}°C - "
                    f"{daily['temperature_2m_max'][i]}°C, "
                    f"rain chance {daily['precipitation_probability_max'][i]}%"
                )
            answer = f"7-day forecast for {name}:\n" + "\n".join(lines)

        elif "humidity" in q:
            answer = f"Humidity in {name} is {humidity}%."

        elif any(x in q for x in ["wind", "breeze"]):
            answer = f"Wind speed in {name} is {wind} km/h."

        elif any(x in q for x in ["rain", "precipitation"]):
            answer = (
                f"Current rain in {name}: {rain} mm. "
                f"Today's precipitation forecast: "
                f"{daily['precipitation_sum'][0]} mm. "
                f"Maximum rain probability today: "
                f"{daily['precipitation_probability_max'][0]}%."
            )

        elif "pressure" in q:
            answer = f"Atmospheric pressure in {name} is {pressure} hPa."

        elif "cloud" in q:
            answer = f"Cloud cover in {name} is {clouds}%."

        elif "uv" in q:
            answer = f"Today's maximum UV index in {name} is {daily['uv_index_max'][0]}."

        elif any(x in q for x in ["sunrise", "sunset"]):
            key = "sunrise" if "sunrise" in q else "sunset"
            answer = f"{key.title()} in {name}: {daily[key][0]}."

        elif any(x in q for x in ["maximum", "highest", "hot"]):
            answer = (
                f"Today's maximum temperature in {name} is "
                f"{daily['temperature_2m_max'][0]}°C."
            )

        elif any(x in q for x in ["minimum", "lowest", "cold"]):
            answer = (
                f"Today's minimum temperature in {name} is "
                f"{daily['temperature_2m_min'][0]}°C."
            )

        elif "condition" in q or "sky" in q:
            answer = f"Current weather condition in {name}: {condition}."

        else:
            answer = (
                f"Current weather in {name}, {state}, {country}:\n"
                f"Temperature: {temperature}°C\n"
                f"Feels like: {feels}°C\n"
                f"Condition: {condition}\n"
                f"Humidity: {humidity}%\n"
                f"Wind speed: {wind} km/h\n"
                f"Rain: {rain} mm\n"
                f"Cloud cover: {clouds}%\n"
                f"Pressure: {pressure} hPa"
            )

        return jsonify({
            "answer": answer,
            "location": f"{name}, {state}, {country}",
            "temperature": temperature,
            "condition": condition,
            "humidity": humidity,
            "wind": wind,
            "daily": daily
        })

    except ValueError as e:
        return jsonify({"error": str(e)}), 404

    except requests.RequestException:
        return jsonify({
            "error": "Weather service is unavailable. Please try again."
        }), 503

    except Exception:
        return jsonify({
            "error": "Something went wrong. Please try again."
        }), 500


if __name__ == "__main__":
    init_db()
    app.run(debug=True)