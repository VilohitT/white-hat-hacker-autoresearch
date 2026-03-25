"""
Configuration for the White Hat Hacker AutoResearch system.
"""

import os

# Target application
TARGET_URL = os.environ.get("TARGET_URL", "http://localhost:5000")

# Attack execution
ATTACK_TIMEOUT = int(os.environ.get("ATTACK_TIMEOUT", "60"))  # seconds per attack run
COOLDOWN = int(os.environ.get("COOLDOWN", "2"))  # seconds between iterations
MAX_ITERATIONS = int(os.environ.get("MAX_ITERATIONS", "0"))  # 0 = infinite

# Agent / LLM settings
AGENT_PROVIDER = os.environ.get("AGENT_PROVIDER", "anthropic")  # "anthropic" or "openai"
AGENT_MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
MAX_HISTORY_CONTEXT = int(os.environ.get("MAX_HISTORY_CONTEXT", "20"))  # last N experiments sent to LLM

# Paths
RESULTS_FILE = "results/latest.json"
HISTORY_FILE = "logs/history.jsonl"
ATTACK_FILE = "attack.py"
PROGRAM_FILE = "program.md"
