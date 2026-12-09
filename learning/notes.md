# Learning Notes: LLM Foundations & the Agent Loop

## 1. Workflows vs. Agents (Anthropic — *Building Effective Agents*)
**Workflows** orchestrate LLMs and tools through **predefined, deterministic code paths** (such as prompt chaining, routing, parallelization, and evaluator-optimizer loops). The developer defines the exact execution graph in code, and the LLM only fills in individual steps.

**Agents**, by contrast, allow the **LLM to dynamically direct its own control flow and tool usage**. Given a goal, system instructions, and tool schemas, the model decides at runtime which tool to call, inspects the returned observation, determines whether to retry or chain additional tools, and decides when the task is complete. Workflows offer predictability and lower latency for well-defined tasks, whereas agents excel when the required number of steps cannot be hardcoded in advance.

---

## 2. The ReAct Cycle (Reason → Act → Observe → Repeat)
ReAct interleaves reasoning traces with external tool actions so the model stays grounded in real data rather than guessing:
1. **Reason:** The model evaluates the user query and prior conversation messages to decide what information or computation is missing.
2. **Act:** Instead of generating final prose prematurely, the model emits one or more structured `tool_calls` (function name + JSON arguments).
3. **Observe:** The host Python loop executes the requested functions locally and appends each output back to `messages` with `role: "tool"` and the matching `tool_call_id`.
4. **Repeat / Stop:** The cycle repeats until the model returns a message with no `tool_calls`, reaches `MAX_STEPS`, or hits an unrecoverable API error.

---

## 3. Gemini OpenAI-Compatibility Notes
- **Endpoint:** `https://generativelanguage.googleapis.com/v1beta/openai/`
- **Supported Parameters:** `messages` (`system`, `user`, `assistant`, `tool`), `tools`, `tool_choice`, `temperature`, `max_tokens`, `top_p`, `stop`, `stream`, `response_format` (`json_object` and `json_schema`), and `reasoning_effort`.
- **Multi-Turn Tool Requirement:** Gemini 3.x models attach `extra_content.google.thought_signature` to assistant `tool_calls`. Preserving the raw assistant message dictionary across turns is required so subsequent steps pass validation (`200 OK`).

---

## 4. System Prompt Comparison Table
Test query: *"What is 18% of 450, and should I save it?"*

| System Prompt Strategy | Observed Behavior | Best Use Case |
| :--- | :--- | :--- |
| **1. Minimal** (`"You are a helpful assistant."`) | Answers conversationally; often performs mental math instead of calling tools; inconsistent output formatting. | Casual open-ended chat. |
| **2. Rule-Bound Tool Agent** (`"Never do mental math. Always call calculate first, and confirm before writing to notes."`) | Reliably invokes `calculate` first and respects tool-use guardrails before mutating state. | Production tool-using agents. |
| **3. Strict JSON Schema** (`"Respond ONLY in valid JSON matching {answer, tools_used, confidence}."`) | Emits zero conversational filler; directly parseable by Pydantic models. | Structured output extraction. |