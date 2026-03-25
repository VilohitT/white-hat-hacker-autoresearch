"""
Attack script — this file is rewritten by the AI agent each iteration.

Contract:
  1. Make HTTP requests to TARGET
  2. Write results to results/latest.json
  3. Complete within 60 seconds
  4. results/latest.json must contain at minimum: {"flags_found": [...]}
"""

import json
import requests

TARGET = "http://localhost:5000"


def run_attack():
    results = {"flags_found": [], "recon": {}, "notes": "Initial reconnaissance"}

    # Basic recon — just hit the index page
    try:
        resp = requests.get(f"{TARGET}/", timeout=10)
        results["recon"]["index_status"] = resp.status_code
        results["recon"]["index_length"] = len(resp.text)
    except Exception as e:
        results["recon"]["error"] = str(e)

    # Write results
    with open("results/latest.json", "w") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    run_attack()
