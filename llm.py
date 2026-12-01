# The LLM behind step 2 (diagnose). Uses whichever key is set in this terminal:
#   ANTHROPIC_API_KEY -> Claude      (model: ANTHROPIC_MODEL, default claude-opus-5-5)
#   OPENAI_API_KEY    -> OpenAI      (model: OPENAI_MODEL,    default gpt-4o-mini)
# Keys are only read from the environment, never from a file.
import os

SYSTEM_PROMPT = """You are an on-call SRE assistant. Given a production alert and notes \
from past incidents, name the most likely cause and the fix.

Reply with exactly one line, nothing else:
- If a past incident clearly matches, start with "SEEN BEFORE: " and give that cause and fix.
- Otherwise start with "NEW: " and give your best cause and fix.
Format after the prefix: <cause>; <fix>"""

SEEN_BEFORE = "SEEN BEFORE: "
NEW = "NEW: "


def provider() -> str:
    """Which LLM this worker will call, or "" if no key is set."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return ""


def _user_prompt(service: str, summary: str, context: str) -> str:
    return (
        f"Alert on service {service}: {summary}\n\n"
        f"Notes from past incidents (from memory):\n{context}"
    )


async def diagnose(service: str, summary: str, context: str) -> str:
    """Ask the LLM for one line: 'SEEN BEFORE: ...' or 'NEW: ...'."""
    which = provider()
    if which == "anthropic":
        text = await _ask_claude(_user_prompt(service, summary, context))
    elif which == "openai":
        text = await _ask_openai(_user_prompt(service, summary, context))
    else:
        raise RuntimeError("set ANTHROPIC_API_KEY or OPENAI_API_KEY in this terminal")
    line = text.strip().splitlines()[0].strip() if text.strip() else ""
    if not line.startswith((SEEN_BEFORE, NEW)):
        # Keep the agent's contract even if the model drifts from the format.
        line = NEW + line
    return line


async def _ask_claude(prompt: str) -> str:
    from anthropic import AsyncAnthropic

    client = AsyncAnthropic()  # reads ANTHROPIC_API_KEY
    response = await client.beta.messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5"),
        max_tokens=16000,
        output_config={"effort": "low"},  # a one-line answer needs little thinking
        # If the model declines, the API retries on a fallback model in the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("the model declined to diagnose this alert")
    return "".join(b.text for b in response.content if b.type == "text")


async def _ask_openai(prompt: str) -> str:
    from openai import AsyncOpenAI

    client = AsyncOpenAI()  # reads OPENAI_API_KEY
    response = await client.chat.completions.create(
        model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    )
    return response.choices[0].message.content or ""
