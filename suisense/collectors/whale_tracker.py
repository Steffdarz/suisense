"""
whale_tracker.py — Detect large transactions on Sui via JSON-RPC.

Scans recent checkpoints for high-value SUI transfers. Uses Sui's
native JSON-RPC methods (suix_queryTransactionBlocks) to find
transactions with large balance changes.

Uses direct JSON-RPC calls — no SDK or API key required.
"""

import os
import logging
from datetime import datetime, timezone
from typing import Any

from .base import make_session

log = logging.getLogger("suisense.whale_tracker")

SUI_RPC = os.environ.get("SUI_RPC", "https://fullnode.testnet.sui.io:443")
WHALE_THRESHOLD_SUI = float(os.environ.get("WHALE_THRESHOLD_SUI", "10000"))
CHECKPOINTS_TO_SCAN = int(os.environ.get("WHALE_CHECKPOINTS_SCAN", "10"))

# SUI has 9 decimals (1 SUI = 1_000_000_000 MIST)
SUI_DECIMALS = 9


class WhaleTracker:
    """Detect large transactions on Sui chain via JSON-RPC."""

    def __init__(
        self,
        rpc_url: str | None = None,
        threshold_sui: float = WHALE_THRESHOLD_SUI,
        checkpoints_to_scan: int = CHECKPOINTS_TO_SCAN,
        timeout: int = 30,
    ):
        self.rpc_url = rpc_url or SUI_RPC
        self.threshold_sui = threshold_sui
        self.checkpoints_to_scan = checkpoints_to_scan
        self.timeout = timeout
        self.session = make_session()

    def _rpc_call(self, method: str, params: list) -> Any:
        """Execute a Sui JSON-RPC call."""
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": 1,
        }
        resp = self.session.post(
            self.rpc_url, json=payload, timeout=self.timeout
        )
        resp.raise_for_status()
        result = resp.json()
        if "error" in result:
            raise RuntimeError(f"RPC error: {result['error']}")
        return result.get("result")

    def _get_latest_checkpoint(self) -> int:
        """Get the latest checkpoint sequence number."""
        result = self._rpc_call(
            "sui_getLatestCheckpointSequenceNumber", []
        )
        return int(result)

    def _get_checkpoint(self, seq: int) -> dict | None:
        """Fetch a checkpoint by sequence number."""
        return self._rpc_call("sui_getCheckpoint", [str(seq)])

    def _get_transaction_block(self, digest: str) -> dict | None:
        """Fetch a transaction block with balance changes."""
        return self._rpc_call(
            "sui_getTransactionBlock",
            [
                digest,
                {
                    "showInput": False,
                    "showEffects": False,
                    "showEvents": False,
                    "showObjectChanges": False,
                    "showBalanceChanges": True,
                },
            ],
        )

    def scan_whale_txs(self) -> dict[str, Any]:
        """Scan recent checkpoints for whale-sized SUI transfers."""
        try:
            latest = self._get_latest_checkpoint()
            start_cp = max(0, latest - self.checkpoints_to_scan + 1)

            whale_txs = []
            total_txs = 0
            total_value_sui = 0.0
            threshold_mist = int(self.threshold_sui * (10**SUI_DECIMALS))

            for cp_seq in range(start_cp, latest + 1):
                cp = self._get_checkpoint(cp_seq)
                if not cp:
                    continue

                digests = cp.get("transactions", [])
                total_txs += len(digests)

                # Sample up to 20 transactions per checkpoint to stay fast
                for digest in digests[:20]:
                    try:
                        tx = self._get_transaction_block(digest)
                        if not tx:
                            continue

                        changes = tx.get("balanceChanges", [])
                        for change in changes:
                            coin_type = change.get("coinType", "")
                            if "0x2::sui::SUI" not in coin_type:
                                continue
                            amount = abs(int(change.get("amount", "0")))
                            value_sui = amount / (10**SUI_DECIMALS)
                            total_value_sui += value_sui

                            if amount >= threshold_mist:
                                whale_txs.append(
                                    {
                                        "tx_digest": digest,
                                        "owner": change.get("owner", {}).get(
                                            "AddressOwner", ""
                                        ),
                                        "value_sui": round(value_sui, 4),
                                        "checkpoint": cp_seq,
                                    }
                                )
                    except Exception:
                        continue

            return {
                "checkpoints_scanned": self.checkpoints_to_scan,
                "checkpoint_range": [start_cp, latest],
                "total_txs": total_txs,
                "total_value_sui": round(total_value_sui, 4),
                "whale_txs": whale_txs[:20],
                "whale_count": len(whale_txs),
                "threshold_sui": self.threshold_sui,
            }
        except Exception as exc:
            log.warning("Whale tracker failed: %s", exc)
            return {
                "checkpoints_scanned": 0,
                "total_txs": 0,
                "total_value_sui": 0,
                "whale_txs": [],
                "whale_count": 0,
                "error": str(exc),
            }

    def collect(self) -> dict[str, Any]:
        """Full whale tracking run."""
        scan = self.scan_whale_txs()
        whale_count = scan.get("whale_count", 0)
        total_txs = scan.get("total_txs", 0) or 1

        whale_ratio = whale_count / total_txs
        activity_score = min(100, int(whale_ratio * 5000))

        return {
            "source": "whale-tracker",
            "whale_count": whale_count,
            "whale_ratio": round(whale_ratio, 6),
            "total_txs": scan.get("total_txs", 0),
            "total_value_sui": scan.get("total_value_sui", 0),
            "whale_txs": scan.get("whale_txs", []),
            "activity_score": activity_score,
            "checkpoints_scanned": scan.get("checkpoints_scanned", 0),
            "checkpoint_range": scan.get("checkpoint_range", [0, 0]),
            "error": scan.get("error"),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
