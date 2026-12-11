#!/usr/bin/env python3
"""Audit daily delivery receipts and recover only cases safe to replay."""
import io
import json
import os
import sys
import zipfile
from pathlib import Path
from datetime import datetime, timezone, timedelta

# This file is executed as `python scripts/delivery_watchdog.py`, which puts
# the scripts/ directory (not the repository root) first on sys.path.
# Add the repository root so the shared top-level delivery_receipts module
# is importable on a clean GitHub Actions runner.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

import requests
from delivery_receipts import validate_receipt

API = "https://api.github.com"
BRT = timezone(timedelta(hours=-3))
REPO = os.environ["REPOSITORY"]
TOKEN = os.environ["GH_TOKEN"]
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}
TARGETS = [
    {"label": "On-Chain principal", "workflow": "run-onchain.yml",
     "receipt": "delivery-receipt-onchain", "report": "onchain", "due": "06:07"},
    {"label": "BTC On-Chain Intelligence", "workflow": "onchain-intelligence.yml",
     "receipt": "delivery-receipt-btc-intelligence", "report": "btc-intelligence", "due": "06:22"},
]


def api_request(method, url, **kwargs):
    response = requests.request(method, url, headers=HEADERS, timeout=30, **kwargs)
    response.raise_for_status()
    return response


def brt_date(run):
    return datetime.fromisoformat(run["created_at"].replace("Z", "+00:00")).astimezone(BRT).date().isoformat()


def valid_artifact(run_id, artifact_name, report):
    artifacts = api_request(
        "GET", f"{API}/repos/{REPO}/actions/runs/{run_id}/artifacts"
    ).json().get("artifacts", [])
    matches = [a for a in artifacts if a.get("name") == artifact_name and not a.get("expired")]
    for artifact in matches:
        blob = api_request("GET", f"{API}/repos/{REPO}/actions/artifacts/{artifact['id']}/zip").content
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            receipt_names = [n for n in archive.namelist() if n.endswith("receipt.json")]
            for name in receipt_names:
                receipt = json.loads(archive.read(name).decode("utf-8"))
                if validate_receipt(receipt, report, str(run_id), REPO):
                    return True, receipt
    return False, None


def notify(messages):
    if not messages:
        return
    bot, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not bot or not chat:
        print("ALERT_NOT_SENT: Telegram bot/chat secrets are missing.")
        return
    response = requests.post(
        f"https://api.telegram.org/bot{bot}/sendMessage",
        json={"chat_id": chat, "text": "\n\n".join(messages), "disable_web_page_preview": True},
        timeout=25,
    )
    response.raise_for_status()
    if response.json().get("ok") is not True:
        raise RuntimeError("Telegram did not confirm watchdog alert")


def main():
    today = datetime.now(BRT).date().isoformat()
    runs = api_request("GET", f"{API}/repos/{REPO}/actions/runs",
                       params={"per_page": 100}).json().get("workflow_runs", [])
    alerts = []

    for target in TARGETS:
        workflow = api_request("GET", f"{API}/repos/{REPO}/actions/workflows/{target['workflow']}").json()
        todays = [r for r in runs if r.get("workflow_id") == workflow["id"] and brt_date(r) == today]
        scheduled = sorted((r for r in todays if r.get("event") == "schedule"),
                           key=lambda r: r.get("created_at", ""), reverse=True)
        dispatches = sorted((r for r in todays if r.get("event") == "workflow_dispatch"),
                            key=lambda r: r.get("created_at", ""), reverse=True)
        latest = scheduled[0] if scheduled else None

        if latest and latest.get("status") in ("queued", "in_progress"):
            print(f"{target['label']}: scheduled run still active; no duplicate dispatch.")
            continue

        if latest and latest.get("conclusion") == "success":
            valid, _ = valid_artifact(latest["id"], target["receipt"], target["report"])
            if valid:
                print(f"{target['label']}: valid delivery receipt confirmed for run {latest['id']}.")
                continue
            alerts.append(
                f"🚨 {target['label']}: run {latest['id']} succeeded but its receipt is missing/invalid. "
                f"Manual review required; no automatic resend to avoid duplicates. "
                f"https://github.com/{REPO}/actions/runs/{latest['id']}"
            )
            continue

        if latest and latest.get("conclusion") in ("failure", "cancelled", "timed_out"):
            # A failed run may have sent some messages before failing. Without a valid
            # complete receipt it is unsafe to replay the entire workflow automatically.
            valid, _ = valid_artifact(latest["id"], target["receipt"], target["report"])
            if valid:
                print(f"{target['label']}: full Telegram delivery receipt is valid; later workflow step failed.")
                continue
            alerts.append(
                f"🚨 {target['label']}: scheduled run {latest['id']} ended {latest.get('conclusion')} "
                "without a complete valid receipt. Possible partial delivery; automatic replay blocked "
                "to prevent duplicates. Inspect logs and reconcile Telegram before rerunning: "
                f"https://github.com/{REPO}/actions/runs/{latest['id']}"
            )
            continue

        active_dispatch = next((r for r in dispatches if r.get("status") in ("queued", "in_progress")), None)
        if active_dispatch:
            print(f"{target['label']}: recovery run {active_dispatch['id']} active; waiting.")
            continue

        confirmed_dispatch = False
        for run in dispatches:
            if run.get("conclusion") == "success":
                valid, _ = valid_artifact(run["id"], target["receipt"], target["report"])
                if valid:
                    confirmed_dispatch = True
                    break
        if confirmed_dispatch:
            print(f"{target['label']}: successful recovery with valid receipt already exists.")
            continue

        # Only auto-dispatch when no scheduled run exists at all: this is the safe,
        # unambiguous missing-run case. A failed/partial run is never blindly replayed.
        if latest is None and not dispatches:
            api_request("POST", f"{API}/repos/{REPO}/actions/workflows/{target['workflow']}/dispatches",
                        json={"ref": "main"})
            alerts.append(
                f"⚠️ {target['label']}: scheduled run missing after {target['due']} BRT. "
                "Automatic workflow_dispatch recovery started; delivery remains unconfirmed until receipt validation. "
                f"https://github.com/{REPO}/actions/workflows/{target['workflow']}"
            )
            print(f"{target['label']}: workflow_dispatch recovery started.")
        elif dispatches:
            latest_dispatch = dispatches[0]
            alerts.append(
                f"🚨 {target['label']}: no valid receipt after recovery run {latest_dispatch['id']} "
                f"(conclusion={latest_dispatch.get('conclusion')}). Manual reconciliation required. "
                f"https://github.com/{REPO}/actions/runs/{latest_dispatch['id']}"
            )
        else:
            alerts.append(f"🚨 {target['label']}: unresolved delivery state; manual inspection required.")

    notify(alerts)


if __name__ == "__main__":
    main()
