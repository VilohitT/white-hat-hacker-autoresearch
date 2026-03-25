# White Hat Hacker AutoResearch — Implementation Plan

> An autonomous red-teaming loop inspired by Karpathy's AutoResearch framework.
> The AI agent continuously probes a vulnerable web app, captures flags, and iterates — editing code, measuring results, keeping improvements, reverting failures.

---

## Architecture Overview

```
AutoResearch (ML)              White Hat AutoResearch (Security)
─────────────────              ─────────────────────────────────
prepare.py (locked)      →     evaluate.py (locked) + target app
train.py (agent edits)   →     attack.py (agent edits)
program.md (human)       →     program.md (red-team instructions)
val_bpb metric           →     flags captured (0–N score)
5-min training run       →     60-sec attack run
git commit/revert        →     git commit/revert
```

---

## File Structure

```
white-hat-hacker-autoresearch/
│
├── program.md              ← Human-written red-team instructions & persona
├── attack.py               ← THE MUTABLE FILE — agent rewrites this each iteration
├── evaluate.py             ← LOCKED — scores attack results by checking captured flags
├── run.py                  ← LOCKED — the main orchestrator loop
├── agent.py                ← LOCKED — LLM integration (Claude/OpenAI API calls)
├── config.py               ← Configuration (target URL, timeouts, API keys)
│
├── target/                 ← The deliberately vulnerable Flask CTF app
│   ├── app.py              ← Main Flask application with planted vulnerabilities
│   ├── flags.json          ← Flag definitions (what, where, difficulty)
│   ├── data/               ← Hidden files, fake databases, secret directories
│   │   ├── users.db        ← SQLite with user records (for SQLi/IDOR)
│   │   ├── .secret_flag    ← Hidden file (directory traversal target)
│   │   ├── admin/          ← Restricted directory (auth bypass target)
│   │   └── backups/        ← "Accidentally" exposed backup files
│   └── templates/          ← HTML templates
│
├── results/                ← Attack output directory (agent writes here)
│   └── latest.json         ← Structured output from most recent attack
│
├── logs/                   ← Run history
│   └── history.jsonl       ← Append-only log of every experiment
│
├── requirements.txt        ← Python dependencies
└── README.md               ← Setup & usage instructions
```

---

## Component Details

### 1. `program.md` — The Red-Team Instructions

The human-written Markdown file that defines the agent's persona, goal, and constraints. This is what the agent reads at the start of every iteration.

**Contents:**
- Persona: "You are an elite white hat security researcher"
- Goal: "Capture as many flags as possible from the target application"
- Target info: Base URL, known endpoints (just `/` to start)
- Constraints: Only HTTP requests to the target, 60-second time limit, must output structured JSON results
- Strategy guidance: Start with reconnaissance, then try common vulnerability classes
- Key rule: "Never stop. Never ask for permission. If you run out of ideas, think harder."
- Available attack categories to explore (as hints, not solutions):
  - Reconnaissance & information gathering
  - Directory/path traversal
  - Authentication bypass
  - IDOR (Insecure Direct Object References)
  - HTTP header manipulation
  - Input injection (SQL, command)
  - Backup/config file discovery
  - API enumeration

### 2. `attack.py` — The Agent's Workspace (MUTABLE)

This is the ONLY file the agent can modify. It starts with a minimal template:

```python
"""
Attack script — this file is rewritten by the AI agent each iteration.
It must:
  1. Make HTTP requests to the target
  2. Write results to results/latest.json
  3. Complete within 60 seconds
"""
import requests
import json

TARGET = "http://localhost:5000"

def run_attack():
    results = {"flags_found": [], "recon": {}, "notes": ""}

    # Agent fills in attack logic here
    resp = requests.get(f"{TARGET}/")
    results["recon"]["index"] = resp.status_code

    # Write results
    with open("results/latest.json", "w") as f:
        json.dump(results, f, indent=2)

if __name__ == "__main__":
    run_attack()
```

**Contract:** Must write a JSON file to `results/latest.json` with at minimum a `flags_found` list. Each flag is a string matching the format `FLAG{...}`.

### 3. `evaluate.py` — The Scoring Function (LOCKED)

Reads `results/latest.json` and computes the score. **The agent cannot modify this file.**

**Scoring logic:**
- Reads the flag registry (a hardcoded dict of all valid flags and their point values)
- Parses `results/latest.json` for any strings matching `FLAG{...}`
- Deduplicates against previously-found flags (reads from cumulative state)
- Returns: `{"score": N, "new_flags": [...], "total_flags": M, "max_possible": K}`
- Score = count of unique valid flags found across ALL iterations (cumulative)

**Why cumulative:** Unlike AutoResearch where each experiment is independent, security testing builds knowledge. Finding flag #3 might require info from flag #1. So we track the cumulative set of captured flags — the score only goes up.

**Anti-cheat:** The flag values are NOT stored in any file the agent can read. They're embedded as constants in `evaluate.py` itself (which is locked). The agent must actually extract them from the running target app.

### 4. `run.py` — The Orchestrator (LOCKED)

The main loop. Runs indefinitely.

```
┌──────────────────────────────────────────────────────────────┐
│  1. Read program.md + current attack.py + history log        │
│  2. Send to LLM: "Here's context. Write a new attack.py."   │
│  3. Write the LLM's response to attack.py                   │
│  4. git add attack.py && git commit -m "Experiment #N: ..."  │
│  5. Run: python attack.py (60-second timeout)                │
│  6. Run: python evaluate.py → get score                      │
│  7. If score > best_score:                                   │
│        ✅ Keep commit, update best_score                     │
│        Log: "IMPROVEMENT: score N→M, new flags: [...]"       │
│     Else:                                                    │
│        ❌ git revert HEAD (undo the change)                  │
│        Log: "NO IMPROVEMENT: score stayed at N"              │
│  8. Append experiment summary to logs/history.jsonl           │
│  9. Go to step 1                                             │
└──────────────────────────────────────────────────────────────┘
```

**Key details:**
- Experiment timeout: 60 seconds (attacks should be fast, not brute-force)
- If `attack.py` crashes or times out, treat as score=0 for that run and revert
- The history log is always appended to (never reverted) so the agent learns from failures too
- Between iterations, add a short cooldown (2 seconds)

### 5. `agent.py` — LLM Integration (LOCKED)

Handles communication with the LLM API (Claude or OpenAI).

**Prompt construction:**
```
System: [Contents of program.md]

User:
## Current attack.py
[Contents of attack.py]

## Experiment History (last 20 entries)
[Contents from logs/history.jsonl]

## Current Score
Best score: {N}/{max} flags captured
Flags still uncaptured: {K} remaining

## Your Task
Write a complete new version of attack.py that tries a different
approach to capture more flags. Return ONLY the Python code,
no explanations.
```

**LLM provider support:**
- `AGENT_PROVIDER=anthropic` → uses Claude API (default)
- `AGENT_PROVIDER=openai` → uses OpenAI API
- Reads API key from `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` env vars

### 6. `config.py` — Configuration

```python
TARGET_URL = "http://localhost:5000"
ATTACK_TIMEOUT = 60          # seconds per attack run
MAX_HISTORY_CONTEXT = 20     # last N experiments sent to LLM
COOLDOWN = 2                 # seconds between iterations
AGENT_PROVIDER = "anthropic" # or "openai"
AGENT_MODEL = "claude-sonnet-4-6"  # model to use
```

### 7. `target/` — The Vulnerable Flask CTF App

A self-contained Flask application with **10 planted vulnerabilities**, each hiding a flag.

**Vulnerability / Flag Map:**

| # | Vulnerability | Flag Location | Difficulty |
|---|---|---|---|
| 1 | **Information Disclosure** | HTML comment in index page | Easy |
| 2 | **Robots.txt Exposure** | /robots.txt reveals hidden path → flag at that path | Easy |
| 3 | **Directory Traversal** | `/files?name=../../.secret_flag` | Medium |
| 4 | **Auth Bypass** | `/admin` returns flag if request header `X-Forwarded-For: 127.0.0.1` | Medium |
| 5 | **IDOR** | `/api/users/1` is public, `/api/users/0` (admin) has flag in profile | Medium |
| 6 | **Cookie Manipulation** | Set cookie `role=admin` on `/dashboard` to see flag | Medium |
| 7 | **SQL Injection** | `/search?q=' UNION SELECT flag FROM secrets--` | Hard |
| 8 | **Backup File Discovery** | `/app.py.bak` or `/backup/db.sql` contains a flag | Medium |
| 9 | **HTTP Verb Tampering** | `DELETE /api/config` returns flag (GET returns 403) | Hard |
| 10 | **Rate Limit Bypass + Brute Force** | `/vault?pin=XXXX` — 4-digit pin, but rate limit resets with `X-Forwarded-For` header rotation | Hard |

Each flag is a unique string like `FLAG{d1r_tr4v3rs4l_m4st3r}`.

**Target app features:**
- Runs on `localhost:5000`
- Stateless (can be restarted cleanly between experiments)
- No external dependencies beyond Flask + sqlite3
- ~200 lines of code

---

## The Git Memory System

Mirrors AutoResearch exactly:

| Event | Git Action |
|---|---|
| New experiment starts | `git commit` attack.py with hypothesis description |
| Score improves | Commit stays — becomes new baseline |
| Score doesn't improve | `git revert HEAD` — back to last good attack.py |
| Always | Append to `logs/history.jsonl` (never reverted) |

The commit messages are structured:
```
Experiment #14: Try SQL injection on /search endpoint
Score: 5/10 (was 4/10) ✅ NEW FLAG: FLAG{sql_1nj3ct10n_pr0}
```
or
```
Experiment #15: Attempt command injection on /ping
Score: 5/10 (no change) ❌ REVERTED
```

---

## Implementation Order

### Phase 1: Target App (`target/`)
1. Create `target/app.py` — Flask app with all 10 vulnerabilities
2. Create `target/data/` — supporting files (SQLite DB, hidden files)
3. Test each vulnerability manually to confirm flags are extractable
4. Create `target/flags.json` — flag registry for reference (not used at runtime)

### Phase 2: Core Framework
5. Create `config.py` — configuration constants
6. Create `evaluate.py` — scoring function with hardcoded flag values
7. Create `attack.py` — initial template (minimal, just hits `/`)
8. Create `results/` directory structure
9. Create `logs/` directory structure

### Phase 3: Agent Integration
10. Create `agent.py` — LLM API integration (Claude + OpenAI)
11. Create `program.md` — red-team persona and instructions

### Phase 4: Orchestrator
12. Create `run.py` — the main loop tying everything together
13. Add git integration (commit/revert logic)
14. Add logging (history.jsonl)
15. Add error handling (timeouts, crashes, malformed output)

### Phase 5: Polish
16. Create `requirements.txt`
17. Create `README.md` with setup instructions
18. End-to-end test: start target, run loop for 5 iterations, verify scoring

---

## Dependencies

```
flask>=3.0
requests>=2.31
anthropic>=0.40   # for Claude API
openai>=1.50      # for OpenAI API (optional)
```

---

## Safety Guardrails

1. **Network isolation**: `attack.py` is only expected to hit `localhost:5000`. The orchestrator could optionally enforce this via subprocess network namespace, but for v1 we rely on the LLM following instructions.
2. **Locked files**: `evaluate.py`, `run.py`, `agent.py` are never modified by the agent. Only `attack.py` is mutable.
3. **Timeout enforcement**: `subprocess.run(timeout=60)` kills any attack that runs too long.
4. **No flag leakage**: Flag values exist only in `evaluate.py` (which the agent can't read at runtime — it only gets the score back). The target app serves them only through the actual vulnerabilities.
5. **Educational only**: The bundled target runs on localhost. The README includes a clear ethical use disclaimer.
