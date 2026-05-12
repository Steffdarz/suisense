"""
Cetus collector — fetches Sui DEX pool data via DeFiLlama.

Cetus is the leading concentrated-liquidity DEX on Sui.
Data sourced from DeFiLlama public endpoints (no API key required).

Three API calls per collect():
  1. GET /protocol/cetus-amm           — TVL snapshot
  2. GET /summary/dexs/cetus-amm       — 24h DEX volume
  3. GET https://yields.llama.fi/pools  — pool-level yield / TVL data
                                          (filtered to cetus on Sui)
"""

from datetime import datetime, timezone
from typing import Any

from .base import make_session

DEFILLAMA_BASE = "https://api.llama.fi"
YIELDS_BASE = "https://yields.llama.fi"

_MIN_POOL_TVL = 50_000


class CetusCollector:
    """Fetch Cetus DEX data on Sui via DeFiLlama."""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.session = make_session()

    def protocol_data(self) -> dict[str, Any]:
        """Fetch Cetus TVL from DeFiLlama protocol endpoint."""
        try:
            resp = self.session.get(
                f"{DEFILLAMA_BASE}/protocol/cetus-amm",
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
            }
        except Exception as exc:
            return {
                "error": str(exc),
                "tvl_sui_usd": 0,
                "tvl_total_usd": 0,
            }

    def dex_volume(self) -> dict[str, Any]:
        """Fetch 24h DEX volume for Cetus via DeFiLlama DEX endpoint."""
        try:
            resp = self.session.get(
                f"{DEFILLAMA_BASE}/summary/dexs/cetus-amm",
                params={
                    "excludeTotalDataChart": "true",
                    "excludeTotalDataChartBreakdown": "true",
                    "dataType": "dailyVolume",
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            total_vol = float(data.get("total24h", 0) or 0)
            return {
                "volume_24h_usd": total_vol,
                "change_1d": data.get("change_1d", 0) or 0,
            }
        except Exception as exc:
            return {"error": str(exc), "volume_24h_usd": 0}

    def top_pools(self, limit: int = 5) -> list[dict[str, Any]]:
        """Return the top Cetus pools on Sui by TVL."""
        try:
            resp = self.session.get(
                f"{YIELDS_BASE}/pools",
                timeout=self.timeout,
            )
            resp.raise_for_status()
            all_pools = resp.json().get("data", [])

            sui_pools = [
                p
                for p in all_pools
                if p.get("project", "").startswith("cetus")
                and p.get("chain", "").lower() == "sui"
                and float(p.get("tvlUsd", 0) or 0) >= _MIN_POOL_TVL
            ]
            sui_pools.sort(
                key=lambda p: float(p.get("tvlUsd", 0) or 0), reverse=True
            )

            return [
                {
                    "symbol": p.get("symbol", ""),
                    "tvl_usd": float(p.get("tvlUsd", 0) or 0),
                    "apy": float(p.get("apy", 0) or 0),
                    "apy_base": float(p.get("apyBase", 0) or 0),
                    "volume_usd_1d": float(p.get("volumeUsd1d", 0) or 0),
                    "pool_id": p.get("pool", ""),
                }
                for p in sui_pools[:limit]
            ]
        except Exception as exc:
            return [{"error": str(exc)}]

    def collect(self) -> dict[str, Any]:
        """Full collection run — TVL, 24h volume, and top 5 pools."""
        proto = self.protocol_data()
        vol = self.dex_volume()
        pools = self.top_pools()

        return {
            "source": "cetus",
            "total_tvl_usd": proto.get("tvl_sui_usd", 0),
            "total_volume_usd": vol.get("volume_24h_usd", 0),
            "top_pools": pools,
            "protocol_detail": proto,
            "volume_detail": vol,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
