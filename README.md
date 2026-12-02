# Tool-Using Terminal Assistant (Custom ReAct Agent Loop)
**Demo Walkthrough:** [Watch the Screen Recording (`agent_loop.mov`)](https://drive.google.com/file/d/1WBJqxE-xkaEpxEHRNDB6DxV6DHDsDjYG/view?usp=sharing)

A lightweight, zero-framework AI terminal assistant built from scratch in Python. It implements a custom **ReAct (Reason → Act → Observe → Repeat)** agent loop on top of the OpenAI-compatible Chat Completions API, allowing seamless switching between **Google Gemini (Free Tier)** and **local Ollama models** purely through environment configuration.

---

## Key Features

- **Framework-Free ReAct Agent Loop (`src/agent/loop.py`):** Manually manages the `messages` array (`system`, `user`, `assistant`, and `tool` roles), parallel tool calls, `tool_call_id` mapping, step limits (`MAX_STEPS`), and error recovery.
- **Provider Portability (`src/agent/config.py`):** Connects to any OpenAI-compatible endpoint (`https://generativelanguage.googleapis.com/v1beta/openai/` for Gemini or `http://localhost:11434/v1` for Ollama) with zero code changes.
- **Automatic JSON Schema Generation (`src/agent/schema_gen.py`):** Dynamically inspects Python function signatures, type hints, and docstrings (`Args:`) to generate OpenAI-compatible tool definitions automatically.
- **Three Built-In Tools (`src/agent/tools.py`):**
  1. `get_weather`: Resolves city coordinates via the Open-Meteo Geocoding API and fetches live temperature, humidity, and wind speed.
  2. `calculate`: Evaluates arithmetic expressions safely using Python's `ast` module (preventing `eval()` injection).
  3. `manage_notes`: Provides persistent local CRUD storage (`add`, `list`, `search`, `delete`) backed by SQLite (`notes.db`).
- **Strict Structured Output:** Validates every final response into a guaranteed **`AnswerSummary`** Pydantic schema (`answer`, `tools_used`, `confidence`).

---

## Project Structure

```text
agent-loop/
├── src/
│   └── agent/
│       ├── __init__.py
│       ├── config.py        # Environment settings & Gemini/Ollama client factory
│       ├── tools.py         # Open-Meteo weather, AST calculator, SQLite notes
│       ├── schema_gen.py    # Auto-generates JSON tool schemas from docstrings/types
│       ├── loop.py          # ReAct agent loop, logging, and Pydantic AnswerSummary
│       └── main.py          # Interactive CLI entrypoint
├── tests/
│   ├── run_tests.py         # Automated 15-question evaluation runner
│   └── questions.md         # Evaluation results across 15 test cases
├── logs/                    # Timestamped execution logs per session
├── .env.example             # Sample environment configuration
├── pyproject.toml           # Project dependencies managed via uv
└── README.md
```

---

## Setup & Installation

### 1. Prerequisites
- Python **3.12+**
- [`uv`](https://docs.astral.sh/uv/) package manager
- A free **Google AI Studio** API key (or **Ollama** installed locally)

### 2. Clone & Install Dependencies
```bash
git clone https://github.com/KhurramDevOps/agent_loop.git
cd agent-loop
uv sync
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and add your credentials:
```bash
cp .env.example .env
```

Edit `.env` to choose your provider:

**Option A: Google Gemini Free Tier**
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_google_ai_studio_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
MAX_STEPS=8
TEMPERATURE=0.1
```

**Option B: Local Ollama (Offline / No API Key Needed)**
```bash
ollama pull qwen2.5:7b
```
```env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen2.5:7b
MAX_STEPS=8
TEMPERATURE=0.1
```

### 4. Run the Assistant & Test Suite
Start the interactive terminal assistant:
```bash
uv run python -m src.agent.main
```

Run the 15-question evaluation suite (outputs to `tests/questions.md`):
```bash
uv run python -m tests.run_tests
```

---

## Architecture

```mermaid
flowchart TD
    User([User Query via CLI]) --> Loop[Agent Loop<br/>messages array & step counter]
    
    Config[.env Config<br/>Gemini Free Tier / Local Ollama] -.->|OpenAI-Compatible Client| Loop
    SchemaGen[schema_gen.py<br/>Auto JSON Schema from Signatures & Docstrings] -.->|TOOL_SCHEMAS| Loop

    Loop -->|1. Reason & Select Tool| LLM[LLM API<br/>gemini-3.5-flash-lite / qwen2.5:7b]
    
    LLM -->|2a. tool_calls + thought_signature| Dispatch{Tool Dispatcher<br/>Parallel Execution}
    Dispatch -->|Open-Meteo API| Weather[get_weather]
    Dispatch -->|Safe AST Eval| Calc[calculate]
    Dispatch -->|SQLite notes.db| Notes[manage_notes]
    
    Weather & Calc & Notes -->|3. role: tool + tool_call_id| Loop
    
    LLM -->|2b. Stop: Final Answer or Max Steps| Formatter[Structured Output Formatter<br/>response_format: json_object]
    Formatter --> Pydantic[Pydantic AnswerSummary<br/>answer, tools_used, confidence]
    Pydantic --> Output([Validated JSON Output & Logs])
```

### Execution Flow
1. **Input & Schema Injection:** `main.py` passes the user's prompt to `run_agent()`, along with auto-generated JSON schemas from `schema_gen.py`.
2. **Reasoning & Tool Selection:** The LLM evaluates the prompt and either emits one or more `tool_calls` or returns a direct answer. Raw assistant payloads (including Gemini's `thought_signature` metadata) are preserved in `messages`.
3. **Tool Execution & Observation:** Each tool runs locally, and its JSON output is appended back to `messages` with `role: "tool"` and the matching `tool_call_id`.
4. **Stop Conditions & Structured Output:** Once no further tools are needed (or `MAX_STEPS` is reached), a structured output pass converts the result into a Pydantic-validated `AnswerSummary` JSON object.

---

## Example Runs (Log Outputs)

### Run 1: Single-Tool Execution (`calculate`)
```text
2026-12-02 15:01:12,104 | INFO | === NEW RUN | Model: gemini-3.5-flash-lite | Query: What is (1450 * 0.18) + 325? ===
2026-12-02 15:01:12,105 | INFO | [Step 1/8] Calling LLM...
2026-12-02 15:01:12,940 | INFO | HTTP Request: POST [https://generativelanguage.googleapis.com/v1beta/openai/chat/completions](https://generativelanguage.googleapis.com/v1beta/openai/chat/completions) "HTTP/1.1 200 OK"
2026-12-02 15:01:12,942 | INFO | [Step 1] Tool Call -> calculate({"expression":"(1450 * 0.18) + 325"})
2026-12-02 15:01:12,943 | INFO | [Step 1] Observation <- {"expression": "(1450 * 0.18) + 325", "result": 586.0}
2026-12-02 15:01:12,943 | INFO | [Step 2/8] Calling LLM...
2026-12-02 15:01:13,612 | INFO | HTTP Request: POST [https://generativelanguage.googleapis.com/v1beta/openai/chat/completions](https://generativelanguage.googleapis.com/v1beta/openai/chat/completions) "HTTP/1.1 200 OK"
2026-12-02 15:01:13,613 | INFO | [Step 2] Final answer reached.
2026-12-02 15:01:14,195 | INFO | Validated AnswerSummary: {"answer":"586","tools_used":["calculate"],"confidence":1.0}
```

### Run 2: Multi-Tool Parallel & Chained Execution (`manage_notes` + `get_weather` + `calculate`)
```text
2026-12-02 15:08:41,310 | INFO | === NEW RUN | Model: gemini-3.5-flash-lite | Query: Search my notes for 'Tokyo', check Lahore's humidity, and compute 85 * 1.2. ===
2026-12-02 15:08:41,311 | INFO | [Step 1/8] Calling LLM...
2026-12-02 15:08:42,284 | INFO | HTTP Request: POST [https://generativelanguage.googleapis.com/v1beta/openai/chat/completions](https://generativelanguage.googleapis.com/v1beta/openai/chat/completions) "HTTP/1.1 200 OK"
2026-12-02 15:08:42,286 | INFO | [Step 1] Tool Call -> manage_notes({"action":"search","query":"Tokyo"})
2026-12-02 15:08:42,288 | INFO | [Step 1] Observation <- {"matches": [{"id": 2, "title": "Tokyo Weather", "content": "Current temperature in Tokyo is 11.5°C with 80% humidity and wind speed of 4.0 km/h.", "created_at": "2026-12-02 15:07:28"}]}
2026-12-02 15:08:42,288 | INFO | [Step 1] Tool Call -> get_weather({"city":"Lahore"})
2026-12-02 15:08:42,910 | INFO | [Step 1] Observation <- {"city": "Lahore", "country": "Pakistan", "temperature_c": 17.1, "humidity_percent": 75, "wind_speed_kmh": 1.3}
2026-12-02 15:08:42,910 | INFO | [Step 1] Tool Call -> calculate({"expression":"85 * 1.2"})
2026-12-02 15:08:42,911 | INFO | [Step 1] Observation <- {"expression": "85 * 1.2", "result": 102.0}
2026-12-02 15:08:42,911 | INFO | [Step 2/8] Calling LLM...
2026-12-02 15:08:43,780 | INFO | HTTP Request: POST [https://generativelanguage.googleapis.com/v1beta/openai/chat/completions](https://generativelanguage.googleapis.com/v1beta/openai/chat/completions) "HTTP/1.1 200 OK"
2026-12-02 15:08:43,781 | INFO | [Step 2] Final answer reached.
2026-12-02 15:08:44,412 | INFO | Validated AnswerSummary: {"answer":"1. Note found for 'Tokyo': Tokyo Weather — Current temperature in Tokyo is 11.5°C with 80% humidity and wind speed of 4.0 km/h.\n2. Lahore Humidity: 75%\n3. Calculation (85 * 1.2): 102","tools_used":["manage_notes","get_weather","calculate"],"confidence":0.95}
```

### Run 3: Graceful Error Handling (`calculate` Division by Zero)
```text
2026-12-02 15:08:19,502 | INFO | === NEW RUN | Model: gemini-3.5-flash-lite | Query: Calculate 10 / 0. ===
2026-12-02 15:08:19,503 | INFO | [Step 1/8] Calling LLM...
2026-12-02 15:08:20,218 | INFO | HTTP Request: POST [https://generativelanguage.googleapis.com/v1beta/openai/chat/completions](https://generativelanguage.googleapis.com/v1beta/openai/chat/completions) "HTTP/1.1 200 OK"
2026-12-02 15:08:20,220 | INFO | [Step 1] Tool Call -> calculate({"expression":"10 / 0"})
2026-12-02 15:08:20,220 | INFO | [Step 1] Observation <- {"error": "Invalid expression '10 / 0': float division by zero"}
2026-12-02 15:08:20,221 | INFO | [Step 2/8] Calling LLM...
2026-12-02 15:08:20,894 | INFO | HTTP Request: POST [https://generativelanguage.googleapis.com/v1beta/openai/chat/completions](https://generativelanguage.googleapis.com/v1beta/openai/chat/completions) "HTTP/1.1 200 OK"
2026-12-02 15:08:20,895 | INFO | [Step 2] Final answer reached.
2026-12-02 15:08:21,508 | INFO | Validated AnswerSummary: {"answer":"Division by zero is undefined.","tools_used":["calculate"],"confidence":0.95}
```

---

## Evaluation & Deliverables

- **15-Question Test Suite:** See [`tests/questions.md`](tests/questions.md) for all 15 prompts, invoked tools, confidence scores, and outputs.
- **Provider Verification:** Tested with both `gemini-3.5-flash-lite` (Google AI Studio OpenAI-compatible API) and `qwen2.5:7b` (local Ollama).