"""
agent.py — Main autonomous agent loop for SuiSense.

Each cycle:
  1. Collect data from DeFiLlama, Cetus, Scallop
  2. Scan for whale transactions via Sui RPC
  3. Analyse the data -> health score + anomaly detection + summary
  4. Submit the report on-chain to the SuiRegistry Move module
  5. Sleep until the next cycle
"""

import json
import os
import time
import logging
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from .collectors import (
    DefiLlamaCollector,
    CetusCollector,
    ScallopCollector,
    WhaleTracker,
)
from .analyzer import MarketAnalyzer
from .onchain import OnChainClient

# Load .env relative to this file
_ENV = Path(__file__).parent / ".env"
load_dotenv(_ENV, override=False)
load_dotenv(Path(__file__).parent.parent.parent / ".env", override=False)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("suisense.agent")

DEFAULT_INTERVAL = int(os.environ.get("AGENT_INTERVAL_SEC", "3600"))  # 1 hour


class SuiSenseAgent:
    """Autonomous DeFi intelligence agent for Sui."""

    def __init__(self, interval_sec: int = DEFAULT_INTERVAL, dry_run: bool = False):
        self.interval = interval_sec
        self.dry_run = dry_run

        self.defillama = DefiLlamaCollector()
        self.cetus = CetusCollector()
        self.scallop = ScallopCollector()
        self.whale_tracker = WhaleTracker()
        self.analyzer = MarketAnalyzer()

        if not dry_run:
            self.onchain = OnChainClient()
        else:
            self.onchain = None
            log.info("Dry-run mode: no on-chain transactions will be sent")

    # -- Public API --

    def run_once(self) -> dict:
        """Execute one full agent cycle."""
        log.info("=== SuiSense cycle started ===")

        # Step 1: Collect
        log.info("Collecting DeFiLlama data ...")
        defi_data = self._safe_collect(self.defillama.collect, "defillama")

        log.info("Collecting Cetus DEX data ...")
        cetus_data = self._safe_collect(self.cetus.collect, "cetus")

        log.info("Collecting Scallop lending data ...")
        scallop_data = self._safe_collect(self.scallop.collect, "scallop")

        log.info("Scanning for whale transactions ...")
        whale_data = self._safe_collect(self.whale_tracker.collect, "whale_tracker")

        # Step 2: Analyse
        log.info("Running market analysis + anomaly detection ...")
        result = self.analyzer.analyze(defi_data, cetus_data, scallop_data, whale_data)
        log.info(
            "Score: %d/100 (%s) | Anomalies: %d | %s",
            result["score"],
            self.analyzer._label(result["score"]),
            len(result.get("anomalies", [])),
            result["summary"][:80],
        )

        # Step 3: Submit on-chain
        if not self.dry_run and self.onchain:
            log.info("Submitting report on-chain ...")
            tx = self.onchain.submit_report(
                data_hash=result["hash"],
                summary=result["summary"],
                sentiment_score=result["score"],
                protocol=result["protocol"],
            )
            result["transaction"] = tx
            log.info("On-chain tx: %s", tx.get("explorer", tx.get("digest")))
        else:
            result["transaction"] = None

        log.info("=== Cycle complete ===")
        return result

    def run_loop(self) -> None:
        """Run the agent in a continuous loop."""
        log.info(
            "SuiSense agent starting (interval=%ds, dry_run=%s)",
            self.interval,
            self.dry_run,
        )
        while True:
            try:
                result = self.run_once()
                self._save_report(result)
            except KeyboardInterrupt:
                log.info("Agent stopped by user.")
                break
            except Exception as exc:
                log.error("Cycle failed: %s", exc, exc_info=True)

            log.info("Sleeping %d seconds ...", self.interval)
            time.sleep(self.interval)

    # -- Helpers --

    @staticmethod
    def _safe_collect(fn, source: str) -> dict:
        try:
            return fn()
        except Exception as exc:
            log.warning("Collector %s failed: %s", source, exc)
            return {"source": source, "error": str(exc)}

    @staticmethod
    def _save_report(result: dict) -> None:
        """Write report JSON to ./reports/ directory."""
        reports_dir = Path("reports")
        reports_dir.mkdir(exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = reports_dir / f"report_{ts}.json"
        with open(path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        log.info("Report saved to %s", path)
