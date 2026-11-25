"""Pre-flight check of the agent model with the real OpenAI API (D107). Costs a fraction of a
cent. Run manually: `uv run python -m app.llm.check_model`.

1. `GET /v1/models/{OPENAI_AGENT_MODEL}`: the model exists and has no shutdown date.
2. One function-calling turn with the agent settings (reasoning effort, temperature): the API
   accepts them; prints the model name the API served and the token counts.

The call is recorded in `llm_calls` like any other, so point DATABASE_URL at the database you
want it in. Nothing secret is printed.
"""

import asyncio
import sys

from app.config import get_settings
from app.enums import LLMPurpose
from app.llm.client import LLMError, OpenAILLMClient, retrieve_model_info

PROBE_TOOL = {
    "type": "function",
    "name": "search_products",
    "description": "Search the shop.",
    "parameters": {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    },
    "strict": True,
}


async def main() -> int:
    settings = get_settings()
    model = settings.openai_agent_model
    if not model:
        print("OPENAI_AGENT_MODEL is not set")
        return 2

    try:
        info = await retrieve_model_info(model)
    except LLMError as exc:
        print(f"models.retrieve failed: {type(exc).__name__}: {exc}")
        return 1
    print(f"model id: {info.id}  owned_by: {info.owned_by}  created: {info.created}")
    print(f"shutdown_date: {info.shutdown_date}")

    effort = settings.agent_reasoning_effort
    try:
        turn = await OpenAILLMClient().call_tools(
            purpose=LLMPurpose.AGENT,
            model=model,
            instructions="You are a shopping assistant. Use the tool to search for the product.",
            input=[{"role": "user", "content": "Mua giúp tôi một bình giữ nhiệt"}],
            tools=[PROBE_TOOL],
            timeout_s=settings.agent_llm_timeout_s,
            temperature=settings.agent_temperature,
            reasoning_effort=effort,
            include=["reasoning.encrypted_content"] if effort is not None else None,
            max_output_tokens=500,
        )
    except LLMError as exc:
        print(f"call_tools failed: {type(exc).__name__}: {exc}")
        return 1
    print(f"served model: {turn.model}")
    print(f"temperature sent: {settings.agent_temperature}  reasoning effort sent: {effort}")
    print(
        f"tokens in/out/reasoning: {turn.input_tokens}/{turn.output_tokens}/"
        f"{turn.reasoning_tokens}  latency_ms: {turn.latency_ms}  cost_micro_usd: "
        f"{turn.cost_micro_usd}"
    )
    print(f"output item types: {[item.get('type') for item in turn.output_items]}")
    print(f"tool calls: {[(c.name, c.arguments) for c in turn.calls]}")
    print(f"text: {turn.text[:200]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
