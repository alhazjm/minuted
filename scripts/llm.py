"""One function, two providers. Returns (parsed_json_dict, usage, cost_usd).

LLM_PROVIDER=openai (default) | anthropic
LLM_MODEL overrides the per-provider default.
Both paths request strict JSON against SCHEMA; both fall back to prompt-only JSON if the schema is rejected.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import common  # noqa: E402,F401  (loads .env for local runs)

# Every object: additionalProperties false + all keys required (OpenAI strict + Anthropic json_schema both need this).
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["format", "tl_dr", "key_points", "decisions", "pending", "risks", "actions", "open_questions", "next_meeting", "new_terms"],
    "properties": {
        "format": {"type": "string", "enum": ["full", "light", "notes"]},
        "tl_dr": {"type": "string"},
        "key_points": {"type": "array", "items": {"type": "string"}},
        "decisions": {"type": "array", "items": {"type": "string"}},
        "pending": {"type": "array", "items": {"type": "string"}},
        "risks": {"type": "array", "items": {"type": "string"}},
        "actions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                    "required": ["owner", "task", "due", "due_assumed", "priority"],
                    "properties": {"owner": {"type": "string"}, "task": {"type": "string"},
                                   "due": {"type": "string"}, "due_assumed": {"type": "boolean"},
                                   "priority": {"type": "string", "enum": ["high", "normal"]}}}},
        "open_questions": {"type": "array", "items": {"type": "string"}},
        "next_meeting": {"type": "string"},
        "new_terms": {"type": "array", "items": {"type": "string"}},
    },
}

DEFAULTS = {"openai": "gpt-5.6-luna", "anthropic": "claude-sonnet-4-6"}  # Luna: OpenAI's cost-tier model (verified developers.openai.com Aug 2026); upgrade path = gpt-5.6-terra
# USD per 1M tokens (input, output). Update when pricing changes; logged into meta.json per run.
PRICES = {  # USD per 1M tokens (input, output). Verified developers.openai.com/api/docs/models, Aug 2026.
    "gpt-5.6-luna": (0.20, 1.20), "gpt-5.6-terra": (2.0, 12.0), "gpt-5.6-sol": (5.0, 30.0), "gpt-5.4-nano": (0.20, 1.25),
    "claude-sonnet-4-6": (3.0, 15.0), "claude-sonnet-5": (2.0, 10.0),
}
MAX_TOKENS = 4000
REASONING_EFFORT = os.environ.get("LLM_REASONING", "low")  # summarisation does not need deep reasoning; "low" keeps hidden tokens down


def provider() -> str:
    return (os.environ.get("LLM_PROVIDER") or "openai").lower()


def model() -> str:
    return os.environ.get("LLM_MODEL") or DEFAULTS[provider()]


def parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    return json.loads(text)


def cost(m: str, usage: dict) -> float:
    i, o = PRICES.get(m, (0.0, 0.0))
    return round(usage["input_tokens"] / 1e6 * i + usage["output_tokens"] / 1e6 * o, 4)


def complete(system: str, user: str) -> tuple[dict, dict, float]:
    p, m = provider(), model()
    if p == "openai":
        data, usage = _openai(system, user, m)
    elif p == "anthropic":
        data, usage = _anthropic(system, user, m)
    else:
        raise SystemExit(f"Unknown LLM_PROVIDER: {p}")
    return data, usage, cost(m, usage)


def _openai(system: str, user: str, m: str) -> tuple[dict, dict]:
    from openai import OpenAI, BadRequestError
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    fmt = {"format": {"type": "json_schema", "name": "call_summary", "schema": SCHEMA, "strict": True}}
    try:
        r = client.responses.create(model=m, instructions=system, input=user, max_output_tokens=MAX_TOKENS,
                                    reasoning={"effort": REASONING_EFFORT}, text=fmt)
    except BadRequestError:
        # schema rejected or reasoning param unsupported on this model: retry plain
        r = client.responses.create(model=m, instructions=system, input=user, max_output_tokens=MAX_TOKENS)
    usage = {"input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens}
    return parse_json(r.output_text), usage


def _anthropic(system: str, user: str, m: str) -> tuple[dict, dict]:
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
    kwargs = dict(model=m, max_tokens=MAX_TOKENS, system=system, messages=[{"role": "user", "content": user}])
    try:
        r = client.messages.create(**kwargs, output_config={"format": {"type": "json_schema", "schema": SCHEMA}})
    except (TypeError, anthropic.BadRequestError):
        r = client.messages.create(**kwargs)
    if getattr(r, "stop_reason", "") == "max_tokens":
        raise ValueError("truncated")
    text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    usage = {"input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens}
    return parse_json(text), usage


if __name__ == "__main__":  # `python scripts/llm.py --list` prints the OpenAI model ids your key can see
    import sys
    if "--list" in sys.argv:
        from openai import OpenAI
        ids = sorted(m.id for m in OpenAI(api_key=os.environ.get("OPENAI_API_KEY")).models.list().data)
        print("\n".join(i for i in ids if i.startswith(("gpt-", "o"))))
    else:
        print(f"provider={provider()} model={model()}")
