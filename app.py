import os
import sqlite3
import platform
import subprocess
import time
import ctypes
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_from_directory
import requests
import pyautogui

from dotenv import load_dotenv

# FIX: Use absolute path so config.env loads correctly regardless of working directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, "config.env"))

OWM_KEY = os.getenv("OWM_KEY", "").strip()
GROQ_KEY = os.getenv("GROQ_KEY", "").strip()
HUGGINGFACE_TOKEN = os.getenv("HUGGINGFACE_TOKEN", "").strip()

DB_PATH = "nexa.db"
GENERATED_DIR = "generated"
os.makedirs(GENERATED_DIR, exist_ok=True)

app = Flask(__name__)

# ---------------- CORS helper ----------------
def _corsify(response):
    """Add CORS headers so browser JS can reach every API endpoint."""
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return response

@app.after_request
def after_request(response):
    return _corsify(response)

# Handle pre-flight OPTIONS requests globally
@app.before_request
def handle_options():
    if request.method == "OPTIONS":
        from flask import make_response
        resp = make_response("", 204)
        return _corsify(resp)

# ---------------- DB ----------------
def db_init():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Tasks table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task TEXT NOT NULL,
            created_at TEXT NOT NULL,
            completed INTEGER DEFAULT 0,
            reminder_time TEXT DEFAULT NULL
        )
    """)

    # FIX: Safe migration — avoid f-string SQL injection; use explicit safe column names
    safe_migrations = {
        "completed": "INTEGER DEFAULT 0",
        "reminder_time": "TEXT DEFAULT NULL"
    }
    for col, definition in safe_migrations.items():
        # col is from a trusted dict, not user input — still validate to be safe
        if col.replace("_", "").isalnum():
            try:
                cur.execute(f"ALTER TABLE tasks ADD COLUMN {col} {definition}")
            except sqlite3.OperationalError:
                pass  # Column already exists

    # Users table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()

def create_admin():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE email=?", ("admin@nexa.com",))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (email, password, created_at) VALUES (?, ?, ?)",
            ("admin@nexa.com", "admin123", datetime.now().isoformat(timespec="seconds"))
        )
    conn.commit()
    conn.close()

db_init()
create_admin()

# ---------------- Pages ----------------
@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip()
    password = (data.get("password") or "").strip()

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE email=? AND password=?", (email, password))
    user = cur.fetchone()
    conn.close()

    if not user:
        return jsonify({"error": "Invalid email or password"}), 401

    return jsonify({"ok": True, "message": "Login successful"})

@app.route("/")
def login_page():
    return render_template("login.html")

@app.route("/index")
def index():
    return render_template("index.html")

@app.route("/tasks")
def tasks_page():
    return render_template("tasks.html")

@app.route("/weather")
def weather_page():
    return render_template("weather.html")

@app.route("/chat")
def chat_page():
    return render_template("chat.html")

@app.route("/image")
def image_page():
    return render_template("image.html")

@app.route("/automation")
def automation_page():
    return render_template("automation.html")

# ---------------- API: Tasks ----------------
@app.route("/api/tasks", methods=["GET"])
def api_list_tasks():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, task, created_at, completed, reminder_time FROM tasks ORDER BY id DESC")
    rows = cur.fetchall()
    conn.close()
    tasks = [
        {
            "id": r[0],
            "task": r[1],
            "created_at": r[2],
            "completed": bool(r[3]),
            "reminder_time": r[4]
        }
        for r in rows
    ]
    return jsonify(tasks)

@app.route("/api/tasks/due", methods=["GET"])
def api_due_reminders():
    # FIX: Use consistent timespec="seconds" so reminder comparisons work correctly
    now = datetime.now().isoformat(timespec="seconds")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT id, task, reminder_time FROM tasks
        WHERE reminder_time IS NOT NULL
          AND reminder_time <= ?
          AND completed = 0
    """, (now,))
    rows = cur.fetchall()
    conn.close()
    due = [{"id": r[0], "task": r[1], "reminder_time": r[2]} for r in rows]
    return jsonify(due)

@app.route("/api/tasks", methods=["POST"])
def api_add_task():
    # FIX: silent=True prevents 400 crash when body is empty or malformed JSON
    data = request.get_json(force=True, silent=True) or {}
    task = (data.get("task") or "").strip()
    reminder_time = (data.get("reminder_time") or "").strip() or None

    if not task:
        return jsonify({"error": "Task cannot be empty"}), 400

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO tasks(task, created_at, completed, reminder_time) VALUES (?, ?, 0, ?)",
        (task, datetime.now().isoformat(timespec="seconds"), reminder_time)
    )
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": new_id})

@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def api_delete_task(task_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

@app.route("/api/tasks/<int:task_id>/complete", methods=["PATCH"])
def api_complete_task(task_id):
    # FIX: silent=True so malformed body doesn't crash
    data = request.get_json(force=True, silent=True) or {}
    completed = 1 if data.get("completed") else 0
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE tasks SET completed=? WHERE id=?", (completed, task_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

@app.route("/api/tasks/<int:task_id>/reminder", methods=["PATCH"])
def api_set_reminder(task_id):
    data = request.get_json(force=True, silent=True) or {}
    reminder_time = (data.get("reminder_time") or "").strip() or None
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE tasks SET reminder_time=? WHERE id=?", (reminder_time, task_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

# ---------------- API: Weather ----------------
# Strategy: try wttr.in FIRST (no API key needed, always free),
#           fall back to OWM only if wttr.in fails and key exists.

def _fetch_wttr(city: str):
    """
    Fetch weather from wttr.in — completely FREE, no API key required.
    Returns (data_dict, error_str, http_status).
    """
    try:
        from urllib.parse import quote
        url = f"https://wttr.in/{quote(city)}?format=j1"
        r = requests.get(url, timeout=(6, 15), headers={"User-Agent": "NexaAI/1.0"})

        if r.status_code == 404 or "Unknown location" in r.text:
            return None, f"City '{city}' not found. Try a different spelling.", 404

        if r.status_code != 200:
            return None, f"wttr.in returned HTTP {r.status_code}.", r.status_code

        payload = r.json()
        current   = payload["current_condition"][0]
        area_info = payload.get("nearest_area", [{}])[0]

        city_name    = area_info.get("areaName",  [{"value": city}])[0]["value"]
        country_name = area_info.get("country",   [{"value": ""}])[0]["value"]
        temp         = float(current["temp_C"])
        feels_like   = float(current["FeelsLikeC"])
        humidity     = int(current["humidity"])
        wind_speed   = round(float(current["windspeedKmph"]) / 3.6, 1)  # km/h → m/s
        desc         = current["weatherDesc"][0]["value"].lower()

        return {
            "city":       city_name,
            "country":    country_name,
            "temp":       temp,
            "feels_like": feels_like,
            "humidity":   humidity,
            "desc":       desc,
            "icon":       "",
            "wind_speed": wind_speed,
            "source":     "wttr.in",
        }, None, 200

    except requests.exceptions.Timeout:
        return None, "wttr.in timed out.", 504
    except requests.exceptions.ConnectionError:
        return None, "Cannot reach wttr.in. Check your internet connection.", 503
    except (KeyError, IndexError, ValueError) as e:
        return None, f"Unexpected wttr.in response: {e}", 502
    except Exception as e:
        return None, f"wttr.in error: {e}", 500


def _fetch_owm(city: str):
    """
    Fetch weather from OpenWeatherMap. Requires OWM_KEY in config.env.
    Returns (data_dict, error_str, http_status).
    """
    if not OWM_KEY:
        return None, "OWM_KEY missing in config.env.", 500
    if len(OWM_KEY) < 20:
        return None, f"OWM_KEY looks invalid ({len(OWM_KEY)} chars). Check config.env.", 500
    try:
        url    = "https://api.openweathermap.org/data/2.5/weather"
        params = {"q": city, "appid": OWM_KEY, "units": "metric"}
        r = requests.get(url, params=params, timeout=(6, 20))
    except requests.exceptions.Timeout:
        return None, "OpenWeatherMap timed out.", 504
    except requests.exceptions.ConnectionError:
        return None, "Cannot reach openweathermap.org.", 503
    try:
        payload = r.json()
    except Exception:
        return None, f"OWM non-JSON response (HTTP {r.status_code}).", 502

    if r.status_code == 401:
        return None, "Invalid or inactive OWM API key (new keys take ~2h to activate).", 401
    if r.status_code == 404:
        return None, f"City '{city}' not found.", 404
    if r.status_code != 200:
        return None, payload.get("message", f"OWM error HTTP {r.status_code}."), r.status_code

    return {
        "city":       payload["name"],
        "country":    payload["sys"]["country"],
        "temp":       payload["main"]["temp"],
        "feels_like": payload["main"]["feels_like"],
        "humidity":   payload["main"]["humidity"],
        "desc":       payload["weather"][0]["description"],
        "icon":       payload["weather"][0]["icon"],
        "wind_speed": payload["wind"]["speed"],
        "source":     "openweathermap",
    }, None, 200


@app.route("/api/weather", methods=["GET"])
def api_weather():
    city = (request.args.get("city") or "").strip()
    if not city:
        return jsonify({"error": "city is required"}), 400

    # Try wttr.in first — no key required
    data, err, status = _fetch_wttr(city)
    if data:
        return jsonify(data)

    # City genuinely not found — no point trying OWM
    if status == 404:
        return jsonify({"error": err}), 404

    # wttr.in had a network error — fall back to OWM if key is configured
    wttr_err = err
    if OWM_KEY and len(OWM_KEY) >= 20:
        data, err, status = _fetch_owm(city)
        if data:
            return jsonify(data)
        return jsonify({"error": f"Both weather sources failed. wttr.in: {wttr_err} | OWM: {err}"}), status

    return jsonify({"error": f"Weather unavailable: {wttr_err}"}), status


@app.route("/api/weather/test", methods=["GET"])
def api_weather_test():
    """Diagnostic — visit /api/weather/test to verify which weather source is working."""
    wttr_data, wttr_err, wttr_status = _fetch_wttr("London")
    if OWM_KEY and len(OWM_KEY) >= 20:
        owm_data, owm_err, owm_status = _fetch_owm("London")
    else:
        owm_data, owm_err, owm_status = None, "OWM_KEY not configured", 500

    return jsonify({
        "wttr_in":       {"success": wttr_data is not None, "status": wttr_status, "result": wttr_data, "error": wttr_err},
        "openweathermap":{"success": owm_data  is not None, "status": owm_status,  "result": owm_data,  "error": owm_err,
                          "key_preview": (OWM_KEY[:4]+"****"+OWM_KEY[-4:]) if len(OWM_KEY)>=8 else "n/a"},
        "active_source": "wttr.in" if wttr_data else ("openweathermap" if owm_data else "none"),
    })

# ---------------- API: Chat (Groq) ----------------
def groq_chat(prompt: str) -> str:
    if not GROQ_KEY:
        return "GROQ_KEY missing in config.env"

    # FIX: Wrap in try/except so Groq network errors return a readable message
    try:
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
        payload = {
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}]
        }
        r = requests.post(url, headers=headers, json=payload, timeout=30)
        if r.status_code != 200:
            return f"Chat error ({r.status_code}): {r.text}"
        j = r.json()
        return j["choices"][0]["message"]["content"]
    except requests.exceptions.Timeout:
        return "Chat service timed out. Please try again."
    except requests.exceptions.ConnectionError:
        return "Cannot reach chat service. Check your internet connection."
    except (KeyError, IndexError) as e:
        return f"Unexpected response format from Groq: {str(e)}"
    except Exception as e:
        return f"Unexpected error: {str(e)}"

@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json(force=True, silent=True) or {}
    prompt = (data.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "prompt is required"}), 400
    reply = groq_chat(prompt)
    return jsonify({"reply": reply})

# ---------------- API: Image (HuggingFace) ----------------
# Model list in priority order — tried one by one until one succeeds.
# FLUX.1-schnell is free, fast (~5s), actively supported on hf-inference as of 2026.
HF_IMAGE_MODELS = [
    "black-forest-labs/FLUX.1-schnell",
    "black-forest-labs/FLUX.1-dev",
    "stabilityai/stable-diffusion-3.5-large",
]

def _try_hf_image(prompt: str, model: str, token: str):
    """Try one HuggingFace model. Returns (image_bytes, error_str)."""
    url = f"https://router.huggingface.co/hf-inference/models/{model}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Wait-For-Model": "true",
    }
    try:
        r = requests.post(url, headers=headers, json={"inputs": prompt}, timeout=120)
    except requests.exceptions.Timeout:
        return None, f"{model}: timed out"
    except requests.exceptions.ConnectionError:
        return None, f"{model}: connection error"

    content_type = r.headers.get("Content-Type", "")

    if r.status_code == 200 and "application/json" not in content_type:
        return r.content, None

    if "application/json" in content_type:
        try:
            j = r.json()
        except Exception:
            return None, f"{model}: non-JSON (HTTP {r.status_code})"
        if isinstance(j, dict) and "error" in j:
            return None, f"{model}: {j['error']}"
        import base64
        if isinstance(j, list) and len(j) > 0 and "image" in j[0]:
            return base64.b64decode(j[0]["image"]), None
        return None, f"{model}: unexpected JSON"

    return None, f"{model}: HTTP {r.status_code}"


@app.route("/api/image", methods=["POST"])
def api_image():
    try:
        data = request.get_json(force=True, silent=True) or {}
        prompt = (data.get("prompt") or "").strip()
        if not prompt:
            return jsonify({"error": "prompt is required"}), 400
        if not HUGGINGFACE_TOKEN:
            return jsonify({"error": "HUGGINGFACE_TOKEN is missing in config.env"}), 500

        errors = []
        for model in HF_IMAGE_MODELS:
            img_bytes, err = _try_hf_image(prompt, model, HUGGINGFACE_TOKEN)
            if img_bytes:
                fname = f"img_{int(time.time())}.png"
                fpath = os.path.join(GENERATED_DIR, fname)
                with open(fpath, "wb") as f:
                    f.write(img_bytes)
                return jsonify({"ok": True, "image_url": f"/generated/{fname}", "model_used": model})
            errors.append(err)

        return jsonify({
            "error": "All image models failed. Check your HuggingFace token permissions.",
            "details": errors
        }), 500

    except requests.exceptions.Timeout:
        return jsonify({"error": "Image generation timed out. Please retry."}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({"error": "Cannot reach HuggingFace. Check your internet connection."}), 503
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/generated/<path:filename>")
def serve_generated(filename):
    return send_from_directory(GENERATED_DIR, filename)

# ---------------- API: Automation (Windows) ----------------
def require_windows():
    return platform.system().lower() == "windows"


def _open_url(url: str):
    """
    Open a URL reliably on Windows even from a Flask server process.
    webbrowser.open() silently fails from non-interactive processes.
    'cmd /c start "" <url>' forces the Windows shell to open the default browser.
    The & in query strings must be escaped as ^& so cmd.exe doesn't choke.
    """
    safe_url = url.replace("&", "^&")
    subprocess.Popen(
        ["cmd", "/c", "start", "", safe_url],
        shell=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )

@app.route("/api/automation", methods=["POST"])
def api_automation():
    import webbrowser
    import urllib.parse

    data = request.get_json(force=True, silent=True) or {}
    action = (data.get("command") or "").strip().lower()

    if not action:
        return jsonify({"error": "command is required"}), 400

    if not require_windows():
        return jsonify({"error": "Automation supported only on Windows"}), 400

    try:
        if action == "notepad":
            subprocess.Popen("notepad")
            return jsonify({"ok": True, "message": "Opened Notepad"})

        if action == "calculator":
            subprocess.Popen("calc")
            return jsonify({"ok": True, "message": "Opened Calculator"})

        if action == "browser":
            # FIX: Use list form for Popen — avoids shell=True security issue
            subprocess.Popen(["cmd", "/c", "start", "chrome"])
            return jsonify({"ok": True, "message": "Opened Browser"})

        if action == "explorer":
            subprocess.Popen("explorer")
            return jsonify({"ok": True, "message": "Opened File Explorer"})

        if action == "lock":
            ctypes.windll.user32.LockWorkStation()
            return jsonify({"ok": True, "message": "Locked screen"})

        if action == "volume_up":
            for _ in range(5):
                pyautogui.press("volumeup")
            return jsonify({"ok": True, "message": "Volume increased"})

        if action == "volume_down":
            for _ in range(5):
                pyautogui.press("volumedown")
            return jsonify({"ok": True, "message": "Volume decreased"})

        if action == "mute":
            pyautogui.press("volumemute")
            return jsonify({"ok": True, "message": "Muted volume"})

        if action == "screenshot":
            fname = f"screenshot_{int(time.time())}.png"
            fpath = os.path.join(GENERATED_DIR, fname)
            img = pyautogui.screenshot()
            img.save(fpath)
            return jsonify({"ok": True, "message": "Screenshot taken", "image_url": f"/generated/{fname}"})

        # FIX: Must check specific prefixes BEFORE generic "search " to avoid wrong matches
        if action.startswith("flipkart search"):
            query = action[len("flipkart search"):].strip()
            if not query:
                return jsonify({"error": "Provide a term e.g. 'flipkart search shoes'"}), 400
            _open_url(f"https://www.flipkart.com/search?q={urllib.parse.quote(query)}")
            return jsonify({"ok": True, "message": f"Searched Flipkart for: {query}"})

        if action.startswith("chrome search"):
            query = action[len("chrome search"):].strip()
            if not query:
                return jsonify({"error": "Provide a term e.g. 'chrome search weather'"}), 400
            _open_url(f"https://www.google.com/search?q={urllib.parse.quote(query)}")
            return jsonify({"ok": True, "message": f"Searched Google for: {query}"})

        if action.startswith("search "):
            query = action[len("search "):].strip()
            _open_url("https://www.google.com")
            time.sleep(2)
            pyautogui.write(query, interval=0.05)
            pyautogui.press("enter")
            return jsonify({"ok": True, "message": f"Searched for: {query}"})

        if action == "open flipkart":
            # FIX: webbrowser.open silently fails from Flask server process on Windows
            _open_url("https://www.flipkart.com")
            return jsonify({"ok": True, "message": "Opened Flipkart"})

        if action == "zoom in":
            pyautogui.hotkey("ctrl", "+")
            return jsonify({"ok": True, "message": "Zoomed in"})

        if action == "zoom out":
            pyautogui.hotkey("ctrl", "-")
            return jsonify({"ok": True, "message": "Zoomed out"})

        if action == "close app":
            pyautogui.hotkey("alt", "f4")
            return jsonify({"ok": True, "message": "Closed active app"})

        return jsonify({"error": f"Unknown command: '{action}'"}), 400

    except Exception as e:
        return jsonify({"error": f"Automation error: {str(e)}"}), 500

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)