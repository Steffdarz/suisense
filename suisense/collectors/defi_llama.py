"""
DeFiLlama collector — pulls TVL and protocol data for Sui.

Uses the public DeFiLlama REST API (no key required).
"""

from datetime import datetime, timezone
from typing import Any

from .base import make_session

DEFILLAMA_BASE = "https://api.llama.fi"

# Top Sui protocols to track
SUI_PROTOCOLS = [
    "cetus-amm",
    "scallop-lend",
    "navi-lending",
    "turbos-finance",
    "bucket-protocol",
    "aftermath-finance",
]


class DefiLlamaCollector:
    """Fetch TVL data for Sui DeFi protocols via DeFiLlama."""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.session = make_session()

    def sui_tvl(self) -> dict[str, Any]:
        """Return total TVL on Sui chain."""
        resp = self.session.get(
            f"{DEFILLAMA_BASE}/v2/chains", timeout=self.timeout
        )
        resp.raise_for_status()
        chains = resp.json()
        for chain in chains:
            if chain.get("name", "").lower() == "sui":
                return {
                    "tvl_usd": chain.get("tvl", 0),
                    "change_1d": chain.get("change_1d", 0),
                    "change_7d": chain.get("change_7d", 0),
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
        return {
            "tvl_usd": 0,
            "change_1d": 0,
            "change_7d": 0,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    def protocol_tvls(self) -> list[dict[str, Any]]:
        """Return TVL snapshots for the tracked Sui protocols."""
        results = []
        for slug in SUI_PROTOCOLS:
            try:
                resp = self.session.get(
                    f"{DEFILLAMA_BASE}/protocol/{slug}", timeout=self.timeout
                )
                resp.raise_for_status()
                data = resp.json()

                current_chain = data.get("currentChainTvls", {})
                sui_tvl = current_chain.get("Sui", 0) or 0

                total_tvl = data.get("currentTvl", 0) or data.get("tvl", 0)
                if isinstance(total_tvl, list):
                    total_tvl = (
                        total_tvl[-1].get("totalLiquidityUSD", 0)
                        if total_tvl
                        else 0
                    )

                results.append(
                    {
                        "protocol": slug,
                        "name": data.get("name", slug),
                        "tvl_total_usd": total_tvl,
                        "tvl_sui_usd": sui_tvl,
                        "category": data.get("category", ""),
                        "change_1d": data.get("change_1d", 0),
                        "change_7d": data.get("change_7d", 0),
                    }
                )
            except Exception as exc:
                results.append({"protocol": slug, "error": str(exc)})
        return results

    def collect(self) -> dict[str, Any]:
        """Full collection run — returns structured data dict."""
        return {
            "source": "defillama",
            "sui_chain": self.sui_tvl(),
            "protocols": self.protocol_tvls(),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
