from .config import Settings, get_client_and_model
from .loop import run_agent, setup_logging


def main() -> None:
    setup_logging()
    settings = Settings()
    client, model = get_client_and_model(settings)
    print(f"Agent ready | Provider: {settings.provider} | Model: {model}")
    print("Type 'exit' to quit.\n")

    while True:
        query = input("You: ").strip()
        if not query or query.lower() in {"exit", "quit"}:
            break
        summary = run_agent(
            client, model, query, max_steps=settings.max_steps, temperature=settings.temperature
        )
        print("\n--- Pydantic AnswerSummary ---")
        print(summary.model_dump_json(indent=2))
        print("------------------------------\n")


if __name__ == "__main__":
    main()