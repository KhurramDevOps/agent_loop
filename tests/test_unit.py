import json
from src.agent.tools import calculate, manage_notes
from src.agent.schema_gen import function_to_tool_schema
from src.agent.loop import compute_confidence


def test_calculate_valid_expressions():
    res = json.loads(calculate("(1450 * 0.18) + 325"))
    assert res["result"] == 586.0

    power_res = json.loads(calculate("2 ** 10"))
    assert power_res["result"] == 1024.0


def test_calculate_blocks_division_by_zero_and_code_injection():
    div_zero = json.loads(calculate("10 / 0"))
    assert "error" in div_zero

    injection = json.loads(calculate('__import__("os").system("echo hacked")'))
    assert "error" in injection


def test_manage_notes_crud_isolated_db(monkeypatch, tmp_path):
    test_db = tmp_path / "test_notes.db"
    monkeypatch.setenv("DB_PATH", str(test_db))

    added = json.loads(manage_notes("add", title="Test Note", content="Hello SQLite"))
    assert added == {"status": "saved", "title": "Test Note"}

    listed = json.loads(manage_notes("list"))
    assert len(listed["notes"]) == 1
    assert listed["notes"][0]["title"] == "Test Note"

    searched = json.loads(manage_notes("search", query="SQLite"))
    assert len(searched["matches"]) == 1

    deleted = json.loads(manage_notes("delete", title="Test Note"))
    assert deleted["deleted_count"] == 1

    empty = json.loads(manage_notes("list"))
    assert empty["notes"] == []


def test_schema_generator_literal_enum_and_required():
    schema = function_to_tool_schema(manage_notes)
    fn = schema["function"]

    assert fn["name"] == "manage_notes"
    assert fn["parameters"]["required"] == ["action"]
    assert fn["parameters"]["properties"]["action"]["enum"] == [
        "add",
        "list",
        "search",
        "delete",
    ]


def test_compute_confidence_signals():
    assert compute_confidence(tool_errors=0, hit_step_limit=False, used_fallback=False) == 1.0
    assert compute_confidence(tool_errors=1, hit_step_limit=False, used_fallback=False) == 0.85
    assert compute_confidence(tool_errors=0, hit_step_limit=True, used_fallback=True) == 0.5