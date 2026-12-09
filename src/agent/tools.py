import ast
import json
import operator
import os
import sqlite3
from pathlib import Path
from typing import Literal
import httpx
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def get_db_path() -> Path:
    configured = os.getenv("DB_PATH", "").strip()
    if not configured:
        return PROJECT_ROOT / "notes.db"
    path = Path(configured)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def get_weather(city: str) -> str:
    """Get current temperature, humidity, and wind speed for a city using Open-Meteo.

    Args:
        city: Name of the city, e.g. 'Sibu', 'Lahore', or 'London'.
    """
    try:
        with httpx.Client(timeout=10.0) as client:
            geo_res = client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "en", "format": "json"},
            )
            geo_res.raise_for_status()
            geo_data = geo_res.json()

            if not geo_data.get("results"):
                return json.dumps({"error": f"City '{city}' not found."})

            place = geo_data["results"][0]
            lat, lon = place["latitude"], place["longitude"]

            weather_res = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
                },
            )
            weather_res.raise_for_status()
            current = weather_res.json().get("current", {})

            return json.dumps({
                "city": place["name"],
                "country": place.get("country", ""),
                "temperature_c": current.get("temperature_2m"),
                "humidity_percent": current.get("relative_humidity_2m"),
                "wind_speed_kmh": current.get("wind_speed_10m"),
            })
    except Exception as exc:
        return json.dumps({"error": f"Weather API failure: {exc}"})


_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("Unsupported mathematical expression")


def calculate(expression: str) -> str:
    """Safely evaluate an arithmetic math expression like '(45 * 1.18) / 2' or '2 ** 10'.

    Args:
        expression: Standard arithmetic expression using +, -, *, /, **, %, and parentheses.
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _safe_eval(tree.body)
        return json.dumps({"expression": expression, "result": round(result, 6)})
    except Exception as exc:
        return json.dumps({"error": f"Invalid expression '{expression}': {exc}"})


def manage_notes(
    action: Literal["add", "list", "search", "delete"],
    title: str = "",
    content: str = "",
    query: str = "",
) -> str:
    """Create, list, search, or delete persistent notes in a local SQLite database.

    Args:
        action: Operation to perform on the notes database.
        title: Note title (required for 'add' and 'delete').
        content: Note body text (required for 'add').
        query: Search keyword (required for 'search').
    """
    db_path = get_db_path()
    _init_db(db_path)
    action_clean = action.lower().strip()
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            if action_clean == "add":
                if not title or not content:
                    return json.dumps({"error": "Both 'title' and 'content' are required to add a note."})
                conn.execute("INSERT INTO notes (title, content) VALUES (?, ?)", (title, content))
                return json.dumps({"status": "saved", "title": title})

            if action_clean == "list":
                rows = conn.execute("SELECT id, title, content, created_at FROM notes ORDER BY id DESC").fetchall()
                return json.dumps({"notes": [dict(r) for r in rows]})

            if action_clean == "search":
                rows = conn.execute(
                    "SELECT id, title, content, created_at FROM notes WHERE title LIKE ? OR content LIKE ?",
                    (f"%{query}%", f"%{query}%"),
                ).fetchall()
                return json.dumps({"matches": [dict(r) for r in rows]})

            if action_clean == "delete":
                cur = conn.execute("DELETE FROM notes WHERE title = ?", (title,))
                return json.dumps({"deleted_count": cur.rowcount, "title": title})

            return json.dumps({"error": f"Unknown action '{action}'. Use add, list, search, or delete."})
    except Exception as exc:
        return json.dumps({"error": f"SQLite error: {exc}"})