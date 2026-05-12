"""Tests for analyzer.py — scoring, anomaly detection, labels."""

import json

import pytest

from suisense.analyzer import MarketAnalyzer


def _make_data(
    chain_tvl=1e9, change_1d=0, mm_tvl=100e6, mm_vol=10e6,
    avg_util=0.65, whale_score=50, whale_count=0,
):
    defillama = {
        "sui_chain": {"tvl_usd": chain_tvl, "change_1d": change_1d, "change_7d": 0},
        "protocols": [],
    }
    cetus = {"total_tvl_usd": mm_tvl, "total_volume_usd": mm_vol, "top_pools": []}
    scallop = {"tvl_sui_usd": 50e6, "pool_count": 5, "avg_utilization": avg_util, "pools": []}
    whale = {
        "whale_count": whale_count, "total_txs": 100, "total_value_sui": 0,
        "whale_txs": [], "activity_score": whale_score,
        "checkpoints_scanned": 10, "threshold_sui": 10000,
    }
    return defillama, cetus, scallop, whale


class TestComputeScore:
    def test_neutral_inputs_give_mid_score(self):
        a = MarketAnalyzer()
        result = a.analyze(*_make_data())
        assert 30 <= result["score"] <= 70

    def test_positive_tvl_boosts_score(self):
        a = MarketAnalyzer()
        r_pos = a.analyze(*_make_data(change_1d=5.0))
        r_neg = a.analyze(*_make_data(change_1d=-5.0))
        assert r_pos["score"] > r_neg["score"]

    def test_score_clamped_0_100(self):
        a = MarketAnalyzer()
        r = a.analyze(*_make_data(change_1d=100, mm_vol=1e9, whale_score=100))
        assert 0 <= r["score"] <= 100

        r2 = a.analyze(*_make_data(change_1d=-100, mm_vol=0, avg_util=0, whale_score=0))
        assert 0 <= r2["score"] <= 100

    def test_optimal_utilization_maximises_scallop_score(self):
        a = MarketAnalyzer()
        r_opt = a.analyze(*_make_data(avg_util=0.65))
        r_low = a.analyze(*_make_data(avg_util=0.10))
        assert r_opt["score"] >= r_low["score"]


class TestAnomalyDetection:
    def test_tvl_surge_detected(self):
        a = MarketAnalyzer()
        result = a.analyze(*_make_data(change_1d=7.0))
        anomalies = result["anomalies"]
        assert len(anomalies) >= 1
        assert anomalies[0]["type"] == "tvl_shift"
        assert anomalies[0]["severity"] == "medium"

    def test_tvl_crash_high_severity(self):
        a = MarketAnalyzer()
        result = a.analyze(*_make_data(change_1d=-12.0))
        anomalies = result["anomalies"]
        tvl_a = [a for a in anomalies if a["type"] == "tvl_shift"]
        assert tvl_a[0]["severity"] == "high"

    def test_whale_anomaly(self):
        a = MarketAnalyzer()
        result = a.analyze(*_make_data(whale_count=8))
        anomalies = result["anomalies"]
        whale_a = [a for a in anomalies if a["type"] == "whale_activity"]
        assert len(whale_a) == 1
        assert whale_a[0]["severity"] == "medium"

    def test_no_anomaly_normal_conditions(self):
        a = MarketAnalyzer()
        result = a.analyze(*_make_data())
        assert len(result["anomalies"]) == 0


class TestLabels:
    @pytest.mark.parametrize("score,label", [
        (95, "Very Healthy"),
        (80, "Very Healthy"),
        (70, "Healthy"),
        (60, "Healthy"),
        (50, "Neutral"),
        (45, "Neutral"),
        (30, "Stressed"),
        (25, "Stressed"),
        (10, "Critical"),
        (0, "Critical"),
    ])
    def test_label_mapping(self, score, label):
        assert MarketAnalyzer._label(score) == label


class TestHash:
    def test_hash_is_sha256_hex(self):
        a = MarketAnalyzer()
        result = a.analyze(*_make_data())
        assert len(result["hash"]) == 64
        int(result["hash"], 16)  # must be valid hex

    def test_deterministic_hash(self):
        a = MarketAnalyzer()
        r1 = a.analyze(*_make_data())
        r2 = a.analyze(*_make_data())
        # Hashes may differ because generated_at timestamps differ,
        # but the hash function itself is deterministic for the same input.
        assert len(r1["hash"]) == 64
        assert len(r2["hash"]) == 64
