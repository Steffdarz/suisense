"""Tests for collectors/cetus.py — Cetus DEX on Sui."""

from unittest.mock import MagicMock

import pytest

from suisense.collectors.cetus import CetusCollector


class TestProtocolData:
    def test_extracts_sui_tvl(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "currentChainTvls": {"Sui": 80e6},
            "currentTvl": 90e6,
            "change_1d": 1.5,
            "change_7d": -2.0,
        }
        mock_resp.raise_for_status = MagicMock()

        c = CetusCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.protocol_data()
        assert result["tvl_sui_usd"] == 80e6
        assert result["change_1d"] == 1.5

    def test_handles_error(self):
        c = CetusCollector()
        c.session = MagicMock()
        c.session.get.side_effect = Exception("fail")

        result = c.protocol_data()
        assert "error" in result
        assert result["tvl_sui_usd"] == 0


class TestDexVolume:
    def test_extracts_volume(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "total24h": 25e6,
            "change_1d": 10.0,
        }
        mock_resp.raise_for_status = MagicMock()

        c = CetusCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.dex_volume()
        assert result["volume_24h_usd"] == 25e6

    def test_handles_error(self):
        c = CetusCollector()
        c.session = MagicMock()
        c.session.get.side_effect = Exception("timeout")

        result = c.dex_volume()
        assert result["volume_24h_usd"] == 0


class TestTopPools:
    def test_filters_cetus_sui_pools(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": [
                {"project": "cetus-amm", "chain": "Sui", "tvlUsd": 200_000, "symbol": "SUI-USDC", "apy": 5.0, "apyBase": 3.0, "volumeUsd1d": 1e6, "pool": "p1"},
                {"project": "cetus-amm", "chain": "Sui", "tvlUsd": 30_000, "symbol": "SUI-WETH", "apy": 2.0, "apyBase": 1.0, "volumeUsd1d": 500, "pool": "p2"},
                {"project": "turbos", "chain": "Sui", "tvlUsd": 100_000, "symbol": "SUI-USDT", "apy": 4.0, "apyBase": 2.0, "volumeUsd1d": 800, "pool": "p3"},
                {"project": "cetus-amm", "chain": "Ethereum", "tvlUsd": 500_000, "symbol": "ETH-USDC", "apy": 6.0, "apyBase": 4.0, "volumeUsd1d": 2e6, "pool": "p4"},
            ]
        }
        mock_resp.raise_for_status = MagicMock()

        c = CetusCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.top_pools(limit=5)
        # Should include only cetus on Sui with TVL >= 50,000
        assert len(result) == 1
        assert result[0]["symbol"] == "SUI-USDC"

    def test_respects_limit(self):
        pools = [
            {"project": "cetus-amm", "chain": "Sui", "tvlUsd": 100_000 + i * 10_000, "symbol": f"P{i}", "apy": 0, "apyBase": 0, "volumeUsd1d": 0, "pool": f"id{i}"}
            for i in range(10)
        ]
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": pools}
        mock_resp.raise_for_status = MagicMock()

        c = CetusCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.top_pools(limit=3)
        assert len(result) == 3

    def test_handles_error(self):
        c = CetusCollector()
        c.session = MagicMock()
        c.session.get.side_effect = Exception("fail")

        result = c.top_pools()
        assert len(result) == 1
        assert "error" in result[0]


class TestCollect:
    def test_collect_keys(self):
        c = CetusCollector()
        c.protocol_data = MagicMock(return_value={"tvl_sui_usd": 80e6, "tvl_total_usd": 90e6})
        c.dex_volume = MagicMock(return_value={"volume_24h_usd": 10e6})
        c.top_pools = MagicMock(return_value=[])

        result = c.collect()
        assert result["source"] == "cetus"
        assert "total_tvl_usd" in result
        assert "total_volume_usd" in result
        assert "top_pools" in result
