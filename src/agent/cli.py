"""CLI chat interface for testing the agent (dev tool)."""

from __future__ import annotations

import asyncio
import os
import sys
import traceback


async def _chat_loop(orchestrator, llm, lang: str) -> None:
    sid, greeting = await orchestrator.start_session("loan_consultation", lang)
    print(f"\n🤖 {greeting}\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "bye"):
            print("Bye!")
            break
        if user_input.lower() == "state":
            state = await orchestrator.get_session_state(sid)
            if state:
                print(f"  Phase: {state['active_phase_id']}")
                print(f"  Status: {state['phase_status']}")
                print(f"  Turns: {state['phase_turn_count']}/{state['total_turn_count']}")
                print(f"  Extractions: {state['extractions']}")
                print(f"  Tool results: {len(state['tool_results'])}")
                print(f"  Complete: {state['workflow_complete']}")
            continue

        try:
            response = await orchestrator.send_message(sid, user_input)
            print(f"\n🤖 {response}\n")
        except Exception:
            traceback.print_exc()
            print()

    await orchestrator.close()
    await llm.close()


def main() -> None:
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("LANGSMITH_TRACING", "false")

    from dotenv import load_dotenv
    load_dotenv()

    from agent.configs.store import ConfigStore
    from agent.llm.sarvam import SarvamClient
    from agent.orchestration.orchestrator import Orchestrator
    # Import to trigger tool registration
    import agent.tools.recommend_product  # noqa: F401

    lang = "en" if "--en" in sys.argv else "hi"

    api_key = os.environ.get("SARVAM_API_KEY", "")
    model = os.environ.get("SARVAM_MODEL", "sarvam-30b")

    config_store = ConfigStore()
    llm = SarvamClient(api_key=api_key, model=model)
    orchestrator = Orchestrator(config_store=config_store, llm=llm)

    asyncio.run(_chat_loop(orchestrator, llm, lang))


if __name__ == "__main__":
    main()
