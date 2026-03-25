"""
LLM Agent integration — LOCKED (the agent must never modify this file).

Handles communication with the LLM API to generate new attack strategies.
Supports both Anthropic (Claude) and OpenAI providers.
"""

import json
import os

import config


def build_prompt(
    program: str,
    current_attack: str,
    history: list[dict],
    eval_result: dict | None,
) -> str:
    """Build the user prompt sent to the LLM."""

    history_text = "No experiments run yet."
    if history:
        recent = history[-config.MAX_HISTORY_CONTEXT:]
        lines = []
        for entry in recent:
            status = "IMPROVED" if entry.get("improved") else "NO CHANGE"
            lines.append(
                f"  Experiment #{entry['iteration']}: {entry.get('hypothesis', 'N/A')}\n"
                f"    Score: {entry.get('score', '?')}/{entry.get('max_score', '?')} — {status}\n"
                f"    New flags: {entry.get('new_flags', [])}\n"
                f"    Error: {entry.get('error', 'None')}"
            )
        history_text = "\n".join(lines)

    score_text = "No evaluation yet."
    if eval_result:
        captured = eval_result.get("total_flags", [])
        score_text = (
            f"Current score: {eval_result['score']}/{eval_result['max_score']} flags captured\n"
            f"Captured so far: {captured}\n"
            f"Remaining: {eval_result['max_score'] - eval_result['score']} flags still hidden\n\n"
            f"Per-vulnerability status:\n"
        )
        for vuln_name, info in eval_result.get("details", {}).items():
            score_text += f"  - {vuln_name}: {info['status']} ({info['difficulty']})\n"

    return f"""## Current attack.py
```python
{current_attack}
```

## Experiment History (last {config.MAX_HISTORY_CONTEXT})
{history_text}

## Current Score
{score_text}

## Your Task
Write a COMPLETE new version of attack.py that tries a different approach to capture more flags.

Requirements:
- Return ONLY valid Python code, no markdown fences, no explanations
- Must write results to results/latest.json
- Must include ALL previously successful attack vectors (to keep the score) PLUS new ones
- Must complete within {config.ATTACK_TIMEOUT} seconds
- Only use: requests, json, os, re, urllib, hashlib, base64, time (standard libs + requests)
- Include error handling so the script doesn't crash

Start your response with the Python code directly (first line should be a docstring or import).
"""


def build_system_prompt(program: str) -> str:
    """Build the system prompt from program.md."""
    return (
        f"{program}\n\n"
        "You are an autonomous red-teaming agent. You write Python attack scripts. "
        "Return ONLY the complete Python code for attack.py. No explanations, no markdown fences. "
        "The first character of your response should be a quote (docstring) or the word 'import'."
    )


def call_anthropic(system_prompt: str, user_prompt: str) -> str:
    """Call the Anthropic Claude API."""
    import anthropic

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    model = config.AGENT_MODEL

    response = client.messages.create(
        model=model,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return response.content[0].text


def call_openai(system_prompt: str, user_prompt: str) -> str:
    """Call the OpenAI API."""
    import openai

    client = openai.OpenAI()  # reads OPENAI_API_KEY from env
    model = config.AGENT_MODEL

    response = client.chat.completions.create(
        model=model,
        max_tokens=4096,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    return response.choices[0].message.content


def generate_attack(
    program: str,
    current_attack: str,
    history: list[dict],
    eval_result: dict | None,
) -> str:
    """
    Ask the LLM to generate a new attack.py.

    Returns the raw Python code string.
    """
    system_prompt = build_system_prompt(program)
    user_prompt = build_prompt(program, current_attack, history, eval_result)

    provider = config.AGENT_PROVIDER.lower()
    if provider == "anthropic":
        raw = call_anthropic(system_prompt, user_prompt)
    elif provider == "openai":
        raw = call_openai(system_prompt, user_prompt)
    else:
        raise ValueError(f"Unknown AGENT_PROVIDER: {provider}")

    # Strip markdown code fences if the LLM wraps its response
    code = raw.strip()
    if code.startswith("```python"):
        code = code[len("```python"):].strip()
    if code.startswith("```"):
        code = code[3:].strip()
    if code.endswith("```"):
        code = code[:-3].strip()

    return code
