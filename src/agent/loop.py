import json
import logging
from datetime import datetime
from pathlib import Path
from pydantic import BaseModel, Field, ValidationError
from openai import OpenAI

from .tools import get_weather, calculate, manage_notes
from .schema_gen import function_to_tool_schema

logger = logging.getLogger("agent_loop")
VALIDATION_FALLBACK_COUNT = 0


def setup_logging(log_dir: Path | None = None) -> Path:
    """Configure file and console logging explicitly (avoids import side effects)."""
    target_dir = log_dir or (Path(__file__).resolve().parents[2] / "logs")
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / f"agent_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)

    return log_file


class AnswerSummary(BaseModel):
    answer: str = Field(..., description="Clear, complete final answer to the user's request.")
    tools_used: list[str] = Field(default_factory=list, description="Exact names of tools invoked during the run.")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Signal-derived confidence score between 0.0 and 1.0.")


TOOL_REGISTRY = {
    "get_weather": get_weather,
    "calculate": calculate,
    "manage_notes": manage_notes,
}
TOOL_SCHEMAS = [function_to_tool_schema(fn) for fn in TOOL_REGISTRY.values()]

SYSTEM_PROMPT = """You are a reliable terminal assistant with access to external tools:
- get_weather: live weather for any city via Open-Meteo
- calculate: exact arithmetic evaluation
- manage_notes: persistent SQLite notes (add, list, search, delete)

Rules:
1. Never guess live weather or do non-trivial math mentally—call the appropriate tool.
2. You may call multiple tools in parallel when independent data is needed.
3. If a tool returns an error, inspect the error message and retry with corrected arguments once.
4. Once you have all required observations, provide a clear final response."""


def compute_confidence(tool_errors: int, hit_step_limit: bool, used_fallback: bool) -> float:
    """Derive a deterministic confidence score from actual execution signals."""
    score = 1.0
    score -= 0.15 * tool_errors
    if hit_step_limit:
        score -= 0.30
    if used_fallback:
        score -= 0.20
    return round(max(0.05, min(1.0, score)), 2)


def _format_structured_summary(
    client: OpenAI,
    model: str,
    draft_answer: str,
    executed_tools: list[str],
    tool_errors: int,
    hit_step_limit: bool,
) -> AnswerSummary:
    global VALIDATION_FALLBACK_COUNT
    computed_conf = compute_confidence(tool_errors, hit_step_limit, used_fallback=False)

    formatter_messages = [
        {"role": "system", "content": "Output ONLY valid JSON matching the AnswerSummary schema."},
        {
            "role": "user",
            "content": (
                f"Format this final answer into JSON.\n"
                f"tools_used: {json.dumps(executed_tools)}\n"
                f"confidence: {computed_conf}\n"
                f"draft_answer: {draft_answer}"
            ),
        },
    ]

    # Prefer strict JSON Schema response_format; fall back to json_object if provider lacks support
    try:
        struct_res = client.chat.completions.create(
            model=model,
            messages=formatter_messages,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "answer_summary",
                    "schema": AnswerSummary.model_json_schema(),
                },
            },
            temperature=0.0,
        )
    except Exception:
        struct_res = client.chat.completions.create(
            model=model,
            messages=formatter_messages,
            response_format={"type": "json_object"},
            temperature=0.0,
        )

    raw_json = struct_res.choices[0].message.content or "{}"
    summary = AnswerSummary.model_validate_json(raw_json)
    summary.tools_used = executed_tools
    summary.confidence = computed_conf
    return summary


def run_agent(
    client: OpenAI,
    model: str,
    user_query: str,
    max_steps: int = 8,
    temperature: float = 0.1,
) -> AnswerSummary:
    global VALIDATION_FALLBACK_COUNT
    logger.info("=== NEW RUN | Model: %s | Query: %s ===", model, user_query)
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]
    executed_tools: list[str] = []
    tool_errors = 0
    hit_step_limit = False
    draft_answer = ""

    for step in range(1, max_steps + 1):
        logger.info("[Step %d/%d] Calling LLM...", step, max_steps)
        try:
            raw_response = client.chat.completions.with_raw_response.create(
                model=model,
                messages=messages,
                tools=TOOL_SCHEMAS,
                tool_choice="auto",
                temperature=temperature,
            )
            payload = raw_response.parse()
            raw_msg = json.loads(raw_response.text)["choices"][0]["message"]
        except Exception as exc:
            detail = getattr(exc, "body", None) or str(exc)
            logger.error("LLM API call failed at step %d: %s", step, detail)
            return AnswerSummary(
                answer=f"Execution stopped due to API error: {detail}",
                tools_used=executed_tools,
                confidence=0.0,
            )

        msg = payload.choices[0].message
        messages.append(raw_msg)

        if not msg.tool_calls:
            draft_answer = msg.content or "No response generated."
            logger.info("[Step %d] Final answer reached.", step)
            break

        for tc in msg.tool_calls:
            fn_name = tc.function.name
            raw_args = tc.function.arguments
            logger.info("[Step %d] Tool Call -> %s(%s)", step, fn_name, raw_args)

            if fn_name not in TOOL_REGISTRY:
                tool_errors += 1
                observation = json.dumps({"error": f"Unknown tool '{fn_name}'"})
            else:
                try:
                    parsed_args = json.loads(raw_args) if raw_args else {}
                    observation = TOOL_REGISTRY[fn_name](**parsed_args)
                    if fn_name not in executed_tools:
                        executed_tools.append(fn_name)
                    if '"error"' in observation:
                        tool_errors += 1
                except Exception as exc:
                    tool_errors += 1
                    observation = json.dumps({"error": f"Tool execution error: {exc}"})

            logger.info("[Step %d] Observation <- %s", step, observation)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": observation,
            })
    else:
        hit_step_limit = True
        logger.warning("Step limit (%d) reached before final answer.", max_steps)
        draft_answer = "Stopped: maximum reasoning steps reached before completing the task."

    try:
        summary = _format_structured_summary(
            client, model, draft_answer, executed_tools, tool_errors, hit_step_limit
        )
        logger.info("Validated AnswerSummary: %s", summary.model_dump_json())
        return summary
    except (ValidationError, Exception) as exc:
        VALIDATION_FALLBACK_COUNT += 1
        logger.warning(
            "Pydantic validation fallback triggered (total=%d): %s",
            VALIDATION_FALLBACK_COUNT,
            exc,
        )
        return AnswerSummary(
            answer=draft_answer,
            tools_used=executed_tools,
            confidence=compute_confidence(tool_errors, hit_step_limit, used_fallback=True),
        )