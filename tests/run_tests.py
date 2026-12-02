import time
from src.agent.config import Settings, get_client_and_model
from src.agent.loop import run_agent

QUESTIONS = [
    "What is the current weather in Sibu?",
    "Check the weather in Lahore right now.",
    "What is (1450 * 0.18) + 325?",
    "Calculate 2 ** 16 divided by 64.",
    "Save a note titled 'Week 1 Goal' with content 'Finish custom agent loop today'.",
    "Show me all my saved notes.",
    "Search my notes for 'agent loop'.",
    "Delete the note titled 'Week 1 Goal'.",
    "Compare the current temperature in Sibu and Kuala Lumpur, and calculate the difference.",
    "Check the weather in Tokyo and save a note titled 'Tokyo Weather' with the temperature.",
    "If a server costs $42.50/month, how much does it cost for 3 years with a 15% discount?",
    "What is the difference between a workflow and an autonomous agent?",
    "What is the weather in AtlantisFakeCity12345?",
    "Calculate 10 / 0.",
    "Search my notes for 'Tokyo', check Lahore's humidity, and compute 85 * 1.2.",
]

def run_with_rate_limit_retry(client, model, query, max_steps, temperature):
    """Retry automatically if Gemini Free Tier 15 RPM quota is hit."""
    for attempt in range(1, 4):
        res = run_agent(client, model, query, max_steps=max_steps, temperature=temperature)
        if "429" not in res.answer and "RESOURCE_EXHAUSTED" not in res.answer:
            return res
        wait_sec = 55
        print(f"  [Rate Limit 429] Waiting {wait_sec}s for quota reset (attempt {attempt}/3)...")
        time.sleep(wait_sec)
    return res

def main() -> None:
    settings = Settings()
    client, model = get_client_and_model(settings)

    sections = [
        f"# Agent Loop Evaluation ({settings.provider} — `{model}`)\n",
        "All 15 evaluation questions testing single-tool calls, parallel tool execution, SQLite persistence, zero-tool reasoning, and error handling.\n",
        "---\n",
    ]

    for idx, q in enumerate(QUESTIONS, start=1):
        print(f"[{idx}/15] Running: {q}")
        res = run_with_rate_limit_retry(
            client, model, q, settings.max_steps, settings.temperature
        )
        tools_str = ", ".join(f"`{t}`" for t in res.tools_used) if res.tools_used else "`None`"

        sections.append(
            f"### Question {idx}: {q}\n\n"
            f"- **Tools Used:** {tools_str}\n"
            f"- **Confidence:** `{res.confidence:.2f}`\n"
            f"- **Final Answer:** {res.answer}\n\n"
            f"---\n"
        )

        # Space out questions (~13s) since each question makes up to 3 LLM calls (15 RPM limit)
        if idx < len(QUESTIONS):
            time.sleep(13)

    with open("tests/questions.md", "w", encoding="utf-8") as f:
        f.write("\n".join(sections))
    print("\nSaved clean, spaced results to tests/questions.md")

if __name__ == "__main__":
    main()