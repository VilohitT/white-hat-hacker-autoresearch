# White Hat Hacker AutoResearch

An autonomous red-teaming loop inspired by [Andrej Karpathy's AutoResearch](https://github.com/karpathy/autoresearch). Instead of optimizing ML training code, the AI agent continuously probes a vulnerable web application for security vulnerabilities — editing attack code, measuring results, and iterating autonomously.

## How It Works

```
┌──────────────────────────────────────────────────────┐
│  1. Agent reads program.md + history for context     │
│  2. LLM generates a new attack.py                    │
│  3. attack.py runs against the target (60s timeout)  │
│  4. evaluate.py scores: how many flags captured?     │
│     ✅ Improved  → git commit (new baseline)         │
│     ❌ No change → git revert (undo)                 │
│  5. Loop forever                                     │
└──────────────────────────────────────────────────────┘
```

## Project Structure

```
├── program.md      ← Human-written red-team instructions (the "what")
├── attack.py       ← THE MUTABLE FILE — AI rewrites this each iteration
├── evaluate.py     ← LOCKED — scores attacks by counting captured flags
├── run.py          ← LOCKED — the main orchestrator loop
├── agent.py        ← LOCKED — LLM API integration (Claude/OpenAI)
├── config.py       ← Configuration
├── target/         ← Deliberately vulnerable Flask CTF app (10 flags)
│   └── app.py
├── results/        ← Attack output (auto-generated)
└── logs/           ← Experiment history (auto-generated)
```

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your API key

```bash
# For Claude (default)
export ANTHROPIC_API_KEY=sk-ant-...

# Or for OpenAI
export AGENT_PROVIDER=openai
export OPENAI_API_KEY=sk-...
```

### 3. Start the vulnerable target app

```bash
python target/app.py
```

### 4. Run the autonomous loop

```bash
python run.py
```

The agent will start probing the target, generating new attack strategies, and iterating. Watch the terminal for live progress — or go to sleep and review the git log in the morning.

## Configuration

Set via environment variables or edit `config.py`:

| Variable | Default | Description |
|---|---|---|
| `TARGET_URL` | `http://localhost:5000` | Target app URL |
| `ATTACK_TIMEOUT` | `60` | Seconds per attack run |
| `AGENT_PROVIDER` | `anthropic` | LLM provider (`anthropic` or `openai`) |
| `AGENT_MODEL` | `claude-sonnet-4-6` | Model to use |
| `MAX_ITERATIONS` | `0` (infinite) | Max experiments (0 = run forever) |
| `MAX_HISTORY_CONTEXT` | `20` | Recent experiments sent to LLM |

## The Target App

A self-contained Flask CTF with 10 planted vulnerabilities:

| # | Category | Difficulty |
|---|---|---|
| 1 | Information Disclosure | Easy |
| 2 | Robots.txt Exposure | Easy |
| 3 | Directory Traversal | Medium |
| 4 | Authentication Bypass | Medium |
| 5 | IDOR | Medium |
| 6 | Cookie Manipulation | Medium |
| 7 | SQL Injection | Hard |
| 8 | Backup File Discovery | Medium |
| 9 | HTTP Verb Tampering | Hard |
| 10 | Rate Limit Bypass | Hard |

## Reviewing Results

```bash
# See experiment history
git log --oneline

# Check current score
python evaluate.py

# View detailed history
cat logs/history.jsonl | python -m json.tool
```

## Ethics Disclaimer

This tool is designed **exclusively for defensive security testing** against the bundled vulnerable application, or applications you own or have explicit written permission to test. Never use it against systems without authorization. The target app runs only on localhost and contains no real data.
