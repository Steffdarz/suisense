"""
analyzer.py — Heuristic + rule-based market intelligence engine for Sui.

Ingests raw collector data and produces a structured Report with:
  - A composite DeFi health score (0 = extreme risk, 100 = very healthy)
  - An anomaly flag when whale activity or TVL shifts exceed thresholds
  - A human-readable summary (<= 280 chars)
  - A full JSON report body (to be hashed and stored on-chain)

No external LLM API key required -- all logic is deterministic.

Scoring weights (v1.0 -- 4-component model):
  Component            Weight   Signal
  1. TVL momentum        30 %   Sui chain 1-day TVL change
  2. Cetus DEX activity  25 %   Volume / TVL ratio on Cetus AMM
  3. Scallop lending     25 %   Average pool utilisation
  4. Whale activity      20 %   Large-tx ratio in recent checkpoints
"""

import hashlib
import json
from datetime import datetime, timezone
from typing import Any


class MarketAnalyzer:
    """Produce market intelligence from raw collected data."""

    # Anomaly thresholds
    TVL_ANOMALY_PCT = 5.0       # 1-day TVL change above this is anomalous
    WHALE_ANOMALY_COUNT = 5     # More than N whale txs in scan window

    def analyze(
        self,
        defillama: dict[str, Any],
        cetus: dict[str, Any],
        scallop: dict[str, Any],
        whale: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        whale = whale or {}
        score = self._compute_score(defillama, cetus, scallop, whale)
        anomalies = self._detect_anomalies(defillama, whale)
        report = self._build_report(
            defillama, cetus, scallop, whale, score, anomalies
        )
        summary = self._build_summary(score, defillama, cetus, whale, anomalies)
        report_json = json.dumps(report, sort_keys=True, separators=(",", ":"))
        data_hash = hashlib.sha256(report_json.encode()).hexdigest()

        return {
            "score": score,
            "summary": summary,
            "protocol": "all",
            "anomalies": anomalies,
            "report": report,
            "hash": data_hash,
            "report_json": report_json,
        }

    def _compute_score(
        self,
        defillama: dict[str, Any],
        cetus: dict[str, Any],
        scallop: dict[str, Any],
        whale: dict[str, Any],
    ) -> int:
        # 1. TVL momentum (30 pts)
        chain = defillama.get("sui_chain", {})
        change_1d = chain.get("change_1d", 0) or 0
        tvl_score = min(100, max(0, int(50 + change_1d * 10)))

        # 2. Cetus DEX activity ratio (25 pts)
        cetus_tvl = cetus.get("total_tvl_usd", 1) or 1
        cetus_vol = cetus.get("total_volume_usd", 0) or 0
        cetus_ratio = cetus_vol / cetus_tvl
        cetus_score = min(100, int(cetus_ratio * 200))

        # 3. Scallop lending pool health (25 pts; optimal utilisation ~60-70%)
        avg_util = scallop.get("avg_utilization")
        if avg_util is not None:
            scallop_score = max(0, 100 - int(abs(float(avg_util) - 0.65) * 200))
        else:
            scallop_score = 50

        # 4. Whale activity (20 pts -- more whales = higher score)
        whale_score = whale.get("activity_score", 50)

        composite = int(
            tvl_score * 0.30
            + cetus_score * 0.25
            + scallop_score * 0.25
            + whale_score * 0.20
        )
        return max(0, min(100, composite))

    def _detect_anomalies(
        self,
        defillama: dict[str, Any],
        whale: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Detect anomalous conditions in the data."""
        anomalies = []
        chain = defillama.get("sui_chain", {})
        change_1d = abs(chain.get("change_1d", 0) or 0)

        if change_1d >= self.TVL_ANOMALY_PCT:
            direction = "surge" if chain.get("change_1d", 0) > 0 else "drop"
            anomalies.append({
                "type": "tvl_shift",
                "severity": "high" if change_1d >= 10 else "medium",
                "detail": f"Sui chain TVL {direction} {change_1d:.1f}% in 24h",
            })

        whale_count = whale.get("whale_count", 0)
        if whale_count >= self.WHALE_ANOMALY_COUNT:
            anomalies.append({
                "type": "whale_activity",
                "severity": "high" if whale_count >= 10 else "medium",
                "detail": (
                    f"{whale_count} whale txs (>={whale.get('threshold_sui', 0):.0f} SUI)"
                    f" in last {whale.get('checkpoints_scanned', 0)} checkpoints"
                ),
            })

        return anomalies

    def _build_report(self, defillama, cetus, scallop, whale, score, anomalies):
        chain = defillama.get("sui_chain", {})
        return {
            "version": "1.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "health_score": score,
            "health_label": self._label(score),
            "anomaly_count": len(anomalies),
            "anomalies": anomalies,
            "sui_chain": {
                "tvl_usd": chain.get("tvl_usd", 0),
                "change_1d_pct": chain.get("change_1d", 0),
                "change_7d_pct": chain.get("change_7d", 0),
            },
            "cetus": {
                "total_tvl_usd": cetus.get("total_tvl_usd", 0),
                "total_volume_usd": cetus.get("total_volume_usd", 0),
                "top_pools": cetus.get("top_pools", [])[:5],
            },
            "scallop": {
                "pool_count": scallop.get("pool_count", 0),
                "pools": scallop.get("pools", [])[:5],
            },
            "whale_activity": {
                "whale_count": whale.get("whale_count", 0),
                "total_txs": whale.get("total_txs", 0),
                "total_value_sui": whale.get("total_value_sui", 0),
                "whale_txs": whale.get("whale_txs", [])[:5],
            },
            "protocols_tracked": defillama.get("protocols", []),
        }

    def _build_summary(self, score, defillama, cetus, whale, anomalies):
        label = self._label(score)
        chain = defillama.get("sui_chain", {})
        tvl = chain.get("tvl_usd", 0)
        chg = chain.get("change_1d", 0) or 0
        tvl_str = f"${tvl / 1e9:.2f}B" if tvl >= 1e9 else f"${tvl / 1e6:.0f}M"
        direction = "up" if chg >= 0 else "down"
        whale_count = whale.get("whale_count", 0)
        anomaly_str = f" {len(anomalies)} anomalies." if anomalies else ""
        summary = (
            f"Sui DeFi: {label} (score {score}/100). "
            f"Chain TVL {tvl_str} {direction}{abs(chg):.1f}% 24h. "
            f"Cetus ${cetus.get('total_tvl_usd', 0) / 1e6:.0f}M TVL. "
            f"{whale_count} whale txs.{anomaly_str} SuiSense report."
        )
        return summary[:280]

    @staticmethod
    def _label(score: int) -> str:
        if score >= 80:
            return "Very Healthy"
        if score >= 60:
            return "Healthy"
        if score >= 45:
            return "Neutral"
        if score >= 25:
            return "Stressed"
        return "Critical"
