import json
import logging
from datetime import datetime
from pathlib import Path
from pydantic import BaseModel, Field, ValidationError
from openai import OpenAI

from .tools import get_weather, calculate, manage_notes
from .schema_gen import function_to_tool_schema

Path("logs").mkdir(exist_ok=True)
log_file = Path("logs") / f"agent_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler()],
)
logger = logging.getLogger("agent_loop")

class AnswerSummary(BaseModel):
    answer: str = Field(..., description="Clear, complete final answer to the user's request.")
    tools_used: list[str] = Field(default_factory=list, description="Exact names of tools invoked during the run.")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0.")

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

def run_agent(client: OpenAI, model: str, user_query: str, max_steps: int = 8, temperature: float = 0.1) -> AnswerSummary:
    logger.info("=== NEW RUN | Model: %s | Query: %s ===", model, user_query)
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]
    executed_tools: list[str] = []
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

        # Append the exact raw message dict so Gemini's extra_content / thought_signature is preserved
        messages.append(raw_msg)

        # Stop condition 1: No tool calls -> model has its final answer
        if not msg.tool_calls:
            draft_answer = msg.content or "No response generated."
            logger.info("[Step %d] Final answer reached.", step)
            break

        # Execute all tool calls (handles parallel tool calling)
        for tc in msg.tool_calls:
            fn_name = tc.function.name
            raw_args = tc.function.arguments
            logger.info("[Step %d] Tool Call -> %s(%s)", step, fn_name, raw_args)

            if fn_name not in TOOL_REGISTRY:
                observation = json.dumps({"error": f"Unknown tool '{fn_name}'"})
            else:
                try:
                    parsed_args = json.loads(raw_args) if raw_args else {}
                    observation = TOOL_REGISTRY[fn_name](**parsed_args)
                    if fn_name not in executed_tools:
                        executed_tools.append(fn_name)
                except Exception as exc:
                    observation = json.dumps({"error": f"Tool execution error: {exc}"})

            logger.info("[Step %d] Observation <- %s", step, observation)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": observation,
            })
    else:
        logger.warning("Step limit (%d) reached before final answer.", max_steps)
        draft_answer = "Stopped: maximum reasoning steps reached before completing the task."

    # Final Structured Output Extraction validated with Pydantic
    formatter_prompt = (
        "Convert the conversation outcome into a valid JSON object matching this exact schema:\n"
        '{"answer": "string", "tools_used": ["string"], "confidence": 0.95}\n'
        f"Actual tools executed in this session: {json.dumps(executed_tools)}.\n"
        f"Draft answer: {draft_answer}"
    )
    try:
        struct_res = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "Output ONLY valid JSON. No markdown fences."},
                {"role": "user", "content": formatter_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        raw_json = struct_res.choices[0].message.content or "{}"
        summary = AnswerSummary.model_validate_json(raw_json)
        # Ground-truth safeguard: ensure tools_used matches actual Python execution
        summary.tools_used = executed_tools
        logger.info("Validated AnswerSummary: %s", summary.model_dump_json())
        return summary
    except (ValidationError, Exception) as exc:
        logger.error("Pydantic validation fallback triggered: %s", exc)
        return AnswerSummary(
            answer=draft_answer,
            tools_used=executed_tools,
            confidence=0.7 if executed_tools else 0.5,
        )