"""
Scallop collector — fetches Sui lending protocol data via DeFiLlama.

Scallop is the leading lending/borrowing protocol on Sui.
Data sourced from DeFiLlama public endpoints (no API key required).
"""

from datetime import datetime, timezone
from typing import Any

from .base import make_session

DEFILLAMA_BASE = "https://api.llama.fi"
YIELDS_BASE = "https://yields.llama.fi"


class ScallopCollector:
    """Fetch Scallop lending data on Sui via DeFiLlama."""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.session = make_session()

    def protocol_data(self) -> dict[str, Any]:
        """Fetch Scallop TVL from DeFiLlama."""
        try:
            resp = self.session.get(
                f"{DEFILLAMA_BASE}/protocol/scallop-lend",
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()

            current_chain = data.get("currentChainTvls", {})
            sui_tvl = float(current_chain.get("Sui", 0) or 0)
            total_tvl = float(data.get("currentTvl", 0) or 0)

            return {
                "tvl_sui_usd": sui_tvl,
                "tvl_total_usd": total_tvl,
                "change_1d": data.get("change_1d", 0),
                "change_7d": data.get("change_7d", 0),
                "category": data.get("category", "Lending"),
            }
        except Exception as exc:
            return {
                "error": str(exc),
                "tvl_sui_usd": 0,
                "tvl_total_usd": 0,
            }

    def yields(self) -> list[dict[str, Any]]:
        """Fetch top Scallop yield pools on Sui."""
        try:
            resp = self.session.get(
                f"{YIELDS_BASE}/pools",
                timeout=self.timeout,
            )
            resp.raise_for_status()
            all_pools = resp.json().get("data", [])
            scallop_sui = [
                p
                for p in all_pools
                if p.get("project", "").startswith("scallop")
                and p.get("chain", "").lower() == "sui"
            ]
            scallop_sui.sort(
                key=lambda p: p.get("tvlUsd", 0), reverse=True
            )
            return [
                {
                    "symbol": p.get("symbol", ""),
                    "tvl_usd": p.get("tvlUsd", 0),
                    "apy": p.get("apy", 0),
                    "apy_base": p.get("apyBase", 0),
                    "utilization_rate": p.get("utilization", None),
                    "pool_id": p.get("pool", ""),
                }
                for p in scallop_sui[:10]
            ]
        except Exception as exc:
            return [{"error": str(exc)}]

    def collect(self) -> dict[str, Any]:
        """Full collection run."""
        proto = self.protocol_data()
        pools = self.yields()
        valid = [p for p in pools if "error" not in p]

        utils = [
            p["utilization_rate"]
            for p in valid
            if p.get("utilization_rate") is not None
        ]
        avg_util = sum(utils) / len(utils) if utils else None

        return {
            "source": "scallop",
            "tvl_sui_usd": proto.get("tvl_sui_usd", 0),
            "pool_count": len(valid),
            "avg_utilization": avg_util,
            "pools": valid,
            "protocol_detail": proto,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
