"""
cli.py — Command-line interface for SuiSense.

Usage:
  python -m suisense run-once          # one analysis cycle (dry-run)
  python -m suisense run-once --live   # one cycle + on-chain submit
  python -m suisense run-loop          # continuous loop (live)
  python -m suisense reports           # list stored reports
  python -m suisense onchain-status    # show on-chain report count
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env", override=False)
load_dotenv(Path(__file__).parent.parent.parent / ".env", override=False)


def cmd_run_once(args):
    from .agent import SuiSenseAgent

    agent = SuiSenseAgent(dry_run=not args.live)
    result = agent.run_once()
    agent._save_report(result)
    anomalies = result.get("anomalies", [])
    print(f"\n{'=' * 60}")
    print(f"  Health Score    : {result['score']}/100")
    print(f"  Label           : {_label(result['score'])}")
    print(f"  Summary         : {result['summary']}")
    print(f"  Data Hash       : {result['hash']}")
    print(f"  Anomalies       : {len(anomalies)}")
    for a in anomalies:
        print(f"    [{a['severity'].upper()}] {a['type']}: {a['detail']}")
    if result.get("transaction"):
        tx = result["transaction"]
        print(f"  Tx Digest       : {tx.get('digest', '-')}")
        print(f"  Explorer        : {tx.get('explorer', '-')}")
    print(f"{'=' * 60}\n")


def cmd_run_loop(args):
    from .agent import SuiSenseAgent

    interval = int(os.environ.get("AGENT_INTERVAL_SEC", "3600"))
    agent = SuiSenseAgent(interval_sec=interval, dry_run=False)
    agent.run_loop()


def cmd_reports(args):
    reports_dir = Path("reports")
    if not reports_dir.exists():
        print("No reports directory found.")
        return
    files = sorted(reports_dir.glob("report_*.json"), reverse=True)
    if not files:
        print("No reports found.")
        return
    for f in files[:10]:
        try:
            data = json.loads(f.read_text())
            print(
                f"  {f.name}  score={data.get('score', '?')}/100"
                f"  anomalies={len(data.get('anomalies', []))}"
                f"  hash={data.get('hash', '?')[:16]}..."
            )
        except Exception:
            print(f"  {f.name}  [unreadable]")


def cmd_onchain_status(args):
    from .onchain import OnChainClient

    try:
        client = OnChainClient()
        count = client.report_count()
        if count < 0:
            print("On-chain query not yet implemented for Sui.")
            print("Use the Sui explorer to view submitted reports.")
        else:
            print(f"On-chain reports: {count}")
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)


def _label(score):
    if score >= 80:
        return "Very Healthy"
    if score >= 60:
        return "Healthy"
    if score >= 45:
        return "Neutral"
    if score >= 25:
        return "Stressed"
    return "Critical"


def main():
    parser = argparse.ArgumentParser(
        prog="suisense",
        description="SuiSense - Autonomous AI DeFi Intelligence Agent for Sui",
    )
    sub = parser.add_subparsers(dest="command")
    p_once = sub.add_parser("run-once", help="Execute one analysis cycle")
    p_once.add_argument(
        "--live", action="store_true", help="Submit report on-chain"
    )
    sub.add_parser("run-loop", help="Run continuous agent loop (always live)")
    sub.add_parser("reports", help="List locally saved reports")
    sub.add_parser("onchain-status", help="Show on-chain report count")

    args = parser.parse_args()
    dispatch = {
        "run-once": cmd_run_once,
        "run-loop": cmd_run_loop,
        "reports": cmd_reports,
        "onchain-status": cmd_onchain_status,
    }
    if args.command in dispatch:
        dispatch[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
