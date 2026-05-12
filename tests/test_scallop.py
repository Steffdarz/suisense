"""Tests for collectors/scallop.py — Scallop lending on Sui."""

from unittest.mock import MagicMock

import pytest

from suisense.collectors.scallop import ScallopCollector


class TestProtocolData:
    def test_extracts_sui_tvl(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "currentChainTvls": {"Sui": 60e6},
            "currentTvl": 65e6,
            "change_1d": -0.5,
            "change_7d": 3.0,
            "category": "Lending",
        }
        mock_resp.raise_for_status = MagicMock()

        c = ScallopCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.protocol_data()
        assert result["tvl_sui_usd"] == 60e6
        assert result["category"] == "Lending"

    def test_handles_error(self):
        c = ScallopCollector()
        c.session = MagicMock()
        c.session.get.side_effect = Exception("fail")

        result = c.protocol_data()
        assert "error" in result


class TestYields:
    def test_filters_scallop_sui(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": [
                {"project": "scallop-lend", "chain": "Sui", "tvlUsd": 20e6, "symbol": "SUI", "apy": 4.0, "apyBase": 3.0, "utilization": 0.65, "pool": "p1"},
                {"project": "scallop-lend", "chain": "Sui", "tvlUsd": 10e6, "symbol": "USDC", "apy": 3.0, "apyBase": 2.0, "utilization": 0.72, "pool": "p2"},
                {"project": "navi", "chain": "Sui", "tvlUsd": 30e6, "symbol": "SUI", "apy": 5.0, "apyBase": 4.0, "utilization": 0.50, "pool": "p3"},
            ]
        }
        mock_resp.raise_for_status = MagicMock()

        c = ScallopCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.yields()
        assert len(result) == 2
        assert result[0]["symbol"] == "SUI"
        assert result[1]["symbol"] == "USDC"

    def test_handles_error(self):
        c = ScallopCollector()
        c.session = MagicMock()
        c.session.get.side_effect = Exception("timeout")

        result = c.yields()
        assert len(result) == 1
        assert "error" in result[0]


class TestCollect:
    def test_avg_utilization_computed(self):
        c = ScallopCollector()
        c.protocol_data = MagicMock(return_value={"tvl_sui_usd": 50e6})
        c.yields = MagicMock(return_value=[
            {"symbol": "SUI", "tvl_usd": 20e6, "apy": 4.0, "apyBase": 3.0, "utilization_rate": 0.60, "pool_id": "p1"},
            {"symbol": "USDC", "tvl_usd": 10e6, "apy": 3.0, "apyBase": 2.0, "utilization_rate": 0.80, "pool_id": "p2"},
        ])

        result = c.collect()
        assert result["source"] == "scallop"
        assert result["avg_utilization"] == pytest.approx(0.70)
        assert result["pool_count"] == 2

    def test_avg_utilization_none_when_no_data(self):
        c = ScallopCollector()
        c.protocol_data = MagicMock(return_value={"tvl_sui_usd": 0})
        c.yields = MagicMock(return_value=[
            {"symbol": "SUI", "tvl_usd": 0, "apy": 0, "apyBase": 0, "utilization_rate": None, "pool_id": "p1"},
        ])

        result = c.collect()
        assert result["avg_utilization"] is None

    def test_collect_with_error_pools(self):
        c = ScallopCollector()
        c.protocol_data = MagicMock(return_value={"tvl_sui_usd": 0})
        c.yields = MagicMock(return_value=[{"error": "fail"}])

        result = c.collect()
        assert result["pool_count"] == 0
