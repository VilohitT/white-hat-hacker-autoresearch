#!/usr/bin/env python3
"""
Orchestrator — LOCKED (the agent must never modify this file).

The main loop that ties everything together:
  1. Reads program.md + attack.py + history
  2. Asks the LLM to generate a new attack.py
  3. Commits, runs, evaluates
  4. Keeps or reverts based on score
  5. Repeats forever
"""

import json
import os
import subprocess
import sys
import time
import textwrap

import config


def read_file(path: str) -> str:
    """Read a file, return empty string if not found."""
    try:
        with open(path, "r") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def load_history() -> list[dict]:
    """Load experiment history from the JSONL log."""
    entries = []
    if os.path.exists(config.HISTORY_FILE):
        with open(config.HISTORY_FILE, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(json.loads(line))
    return entries


def append_history(entry: dict):
    """Append a single experiment entry to the history log."""
    os.makedirs(os.path.dirname(config.HISTORY_FILE), exist_ok=True)
    with open(config.HISTORY_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")


def git_commit(message: str):
    """Stage attack.py and commit."""
    subprocess.run(["git", "add", config.ATTACK_FILE], check=True)
    subprocess.run(["git", "add", config.RESULTS_FILE], check=True, capture_output=True)
    subprocess.run(["git", "add", config.HISTORY_FILE], check=True, capture_output=True)
    subprocess.run(["git", "add", "results/captured_flags.json"], check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", message, "--allow-empty"],
        check=True,
        capture_output=True,
    )


def git_revert_attack():
    """Revert attack.py to the last committed version."""
    subprocess.run(
        ["git", "checkout", "HEAD~1", "--", config.ATTACK_FILE],
        check=True,
        capture_output=True,
    )
    # Still commit the history log (we always keep logs)
    subprocess.run(["git", "add", config.HISTORY_FILE], capture_output=True)
    subprocess.run(["git", "add", "results/captured_flags.json"], capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "Revert attack.py (no improvement), keep logs",
         "--allow-empty"],
        capture_output=True,
    )


def run_attack() -> tuple[bool, str]:
    """
    Execute attack.py with a timeout.

    Returns (success: bool, error_message: str).
    """
    os.makedirs("results", exist_ok=True)

    try:
        result = subprocess.run(
            [sys.executable, config.ATTACK_FILE],
            timeout=config.ATTACK_TIMEOUT,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return False, f"Exit code {result.returncode}: {result.stderr[:500]}"
        return True, ""
    except subprocess.TimeoutExpired:
        return False, f"Timed out after {config.ATTACK_TIMEOUT}s"
    except Exception as e:
        return False, str(e)


def run_evaluation() -> dict:
    """Run evaluate.py and return the result dict."""
    result = subprocess.run(
        [sys.executable, "evaluate.py"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return {"score": 0, "max_score": 10, "new_flags": [], "total_flags": [], "details": {}}
    return json.loads(result.stdout)


def extract_hypothesis(code: str) -> str:
    """Extract a brief hypothesis from the attack code's docstring or first comment."""
    for line in code.split("\n"):
        line = line.strip()
        if line.startswith("#") and not line.startswith("#!"):
            return line.lstrip("# ")[:100]
        if line.startswith('"""') or line.startswith("'''"):
            # Try to get content of docstring
            content = line.strip("\"'").strip()
            if content:
                return content[:100]
    return "New attack approach"


def print_banner():
    """Print startup banner."""
    print(textwrap.dedent("""
    ╔══════════════════════════════════════════════════════════╗
    ║     White Hat Hacker AutoResearch                       ║
    ║     Autonomous Red-Teaming Loop                         ║
    ╠══════════════════════════════════════════════════════════╣
    ║  Target:   {target:<43s} ║
    ║  Provider: {provider:<43s} ║
    ║  Model:    {model:<43s} ║
    ║  Timeout:  {timeout:<43s} ║
    ╚══════════════════════════════════════════════════════════╝
    """.format(
        target=config.TARGET_URL,
        provider=config.AGENT_PROVIDER,
        model=config.AGENT_MODEL,
        timeout=f"{config.ATTACK_TIMEOUT}s per attack",
    )))


def main():
    import agent  # import here so missing API keys don't crash --help

    print_banner()

    # Verify target is reachable
    print("[*] Checking target availability...")
    try:
        import requests
        resp = requests.get(config.TARGET_URL, timeout=5)
        print(f"[+] Target is up (HTTP {resp.status_code})")
    except Exception as e:
        print(f"[!] ERROR: Target not reachable at {config.TARGET_URL}")
        print(f"    Start the target first: python target/app.py")
        print(f"    Error: {e}")
        sys.exit(1)

    best_score = 0
    iteration = 0

    # Load existing state
    history = load_history()
    if history:
        best_score = max(e.get("score", 0) for e in history)
        iteration = history[-1].get("iteration", 0)
        print(f"[*] Resuming from iteration {iteration}, best score: {best_score}")

    # Check if we already captured everything
    eval_result = run_evaluation()
    if eval_result["score"] >= eval_result["max_score"]:
        print(f"[*] All {eval_result['max_score']} flags already captured! Nothing left to do.")
        return

    print(f"[*] Current score: {eval_result['score']}/{eval_result['max_score']}")
    print(f"[*] Starting autonomous loop...\n")

    while True:
        iteration += 1
        max_iter = config.MAX_ITERATIONS
        if max_iter > 0 and iteration > max_iter:
            print(f"\n[*] Reached MAX_ITERATIONS ({max_iter}). Stopping.")
            break

        print(f"{'='*60}")
        print(f"  Experiment #{iteration}")
        print(f"{'='*60}")

        # 1. Read context
        program = read_file(config.PROGRAM_FILE)
        current_attack = read_file(config.ATTACK_FILE)

        # 2. Ask LLM for new attack
        print("[*] Asking LLM for a new attack strategy...")
        try:
            new_code = agent.generate_attack(
                program=program,
                current_attack=current_attack,
                history=history,
                eval_result=eval_result,
            )
        except Exception as e:
            print(f"[!] LLM error: {e}")
            entry = {
                "iteration": iteration,
                "hypothesis": "LLM_ERROR",
                "score": best_score,
                "max_score": eval_result.get("max_score", 10),
                "new_flags": [],
                "improved": False,
                "error": str(e),
            }
            append_history(entry)
            history.append(entry)
            time.sleep(config.COOLDOWN)
            continue

        hypothesis = extract_hypothesis(new_code)
        print(f"[*] Hypothesis: {hypothesis}")

        # 3. Write new attack.py
        with open(config.ATTACK_FILE, "w") as f:
            f.write(new_code)

        # 4. Git commit the new attempt
        commit_msg = f"Experiment #{iteration}: {hypothesis}"
        try:
            git_commit(commit_msg)
        except subprocess.CalledProcessError as e:
            print(f"[!] Git commit failed: {e}")

        # 5. Run the attack
        print(f"[*] Running attack (timeout: {config.ATTACK_TIMEOUT}s)...")
        success, error = run_attack()

        if not success:
            print(f"[!] Attack failed: {error}")
            eval_result_new = {"score": best_score, "max_score": 10, "new_flags": [], "total_flags": []}
        else:
            # 6. Evaluate
            print("[*] Evaluating results...")
            eval_result_new = run_evaluation()

        new_score = eval_result_new["score"]
        new_flags = eval_result_new.get("new_flags", [])
        max_score = eval_result_new.get("max_score", 10)

        # 7. Keep or revert
        improved = new_score > best_score
        if improved:
            print(f"[+] IMPROVEMENT: {best_score}/{max_score} → {new_score}/{max_score}")
            if new_flags:
                print(f"[+] NEW FLAGS: {new_flags}")
            best_score = new_score
            eval_result = eval_result_new
        else:
            print(f"[-] No improvement (score: {new_score}/{max_score}, best: {best_score}/{max_score})")
            if success:
                # Revert attack.py but keep the evaluation state
                # (cumulative flags are never lost)
                eval_result = eval_result_new
            try:
                git_revert_attack()
            except subprocess.CalledProcessError:
                pass  # revert is best-effort

        # 8. Log
        entry = {
            "iteration": iteration,
            "hypothesis": hypothesis,
            "score": new_score,
            "max_score": max_score,
            "best_score": best_score,
            "new_flags": new_flags,
            "improved": improved,
            "error": error if not success else None,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        append_history(entry)
        history.append(entry)

        # Check if all flags captured
        if best_score >= max_score:
            print(f"\n{'='*60}")
            print(f"  ALL {max_score} FLAGS CAPTURED!")
            print(f"  Completed in {iteration} experiments.")
            print(f"{'='*60}")
            try:
                git_commit(f"All {max_score} flags captured in {iteration} experiments!")
            except subprocess.CalledProcessError:
                pass
            break

        # 9. Cooldown
        time.sleep(config.COOLDOWN)


if __name__ == "__main__":
    main()
