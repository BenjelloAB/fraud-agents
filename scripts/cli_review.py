"""Review a paused case.

    python scripts/cli_review.py CASE_ID                  # show, then prompt
    python scripts/cli_review.py CASE_ID --outcome approved --note "called customer"
    python scripts/cli_review.py CASE_ID --variant linear
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agents.graph_app import build_supervisor_app, pending_interrupt, resume_case  # noqa: E402
from src.agents.variants.linear_chain import build_linear_chain_app  # noqa: E402

CHOICES = {"a": "approved", "r": "rejected", "t": "timeout_challenge"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("case_id")
    ap.add_argument("--outcome", choices=list(CHOICES.values()))
    ap.add_argument("--final-action", choices=["APPROVE", "CHALLENGE"], help="only used when rejecting")
    ap.add_argument("--note")
    ap.add_argument("--variant", choices=["supervisor", "linear"], default="supervisor")
    args = ap.parse_args()

    app = build_supervisor_app() if args.variant == "supervisor" else build_linear_chain_app()
    info = pending_interrupt(app, args.case_id)
    if info is None:
        print(f"No pending review for case {args.case_id}.")
        return 1
    print(json.dumps(info, indent=2))

    outcome, note, final_action = args.outcome, args.note, args.final_action
    if outcome is None:
        choice = input("[a]pprove / [r]eject / [t]imeout->challenge / [q]uit: ").strip().lower()
        if choice not in CHOICES:
            print("Left pending.")
            return 0
        outcome = CHOICES[choice]
        if outcome == "rejected" and final_action is None:
            final_action = "APPROVE" if input("Downgrade to APPROVE? [y/N]: ").lower() == "y" else "CHALLENGE"
        note = note or input("Note (optional, max 200 chars): ") or None

    state = resume_case(app, args.case_id, outcome, note, final_action)
    d = state["decision"]
    print(f"Final action: {d.action} (human: {d.human_outcome}, status: {d.status})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
