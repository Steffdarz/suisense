"""Tests for collectors/defi_llama.py — DeFiLlama Sui data."""

from unittest.mock import MagicMock, patch

import pytest

from suisense.collectors.defi_llama import DefiLlamaCollector, SUI_PROTOCOLS


class TestSuiTvl:
    def test_extracts_sui_chain(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {"name": "Ethereum", "tvl": 50e9, "change_1d": 1.2},
            {"name": "Sui", "tvl": 1.5e9, "change_1d": 2.5, "change_7d": -1.0},
        ]
        mock_resp.raise_for_status = MagicMock()

        c = DefiLlamaCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.sui_tvl()
        assert result["tvl_usd"] == 1.5e9
        assert result["change_1d"] == 2.5
        assert result["change_7d"] == -1.0

    def test_missing_sui_returns_zero(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = [{"name": "Ethereum", "tvl": 50e9}]
        mock_resp.raise_for_status = MagicMock()

        c = DefiLlamaCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.sui_tvl()
        assert result["tvl_usd"] == 0


class TestProtocolTvls:
    def test_returns_list_of_protocols(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "name": "Cetus",
            "currentChainTvls": {"Sui": 100e6},
            "currentTvl": 120e6,
            "category": "Dexes",
            "change_1d": 3.0,
            "change_7d": -0.5,
        }
        mock_resp.raise_for_status = MagicMock()

        c = DefiLlamaCollector()
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c.protocol_tvls()
        assert len(result) == len(SUI_PROTOCOLS)
        assert result[0]["tvl_sui_usd"] == 100e6

    def test_handles_api_error(self):
        c = DefiLlamaCollector()
        c.session = MagicMock()
        c.session.get.side_effect = Exception("timeout")

        result = c.protocol_tvls()
        assert all("error" in r for r in result)


class TestCollect:
    def test_collect_structure(self):
        c = DefiLlamaCollector()
        c.session = MagicMock()
        chain_resp = MagicMock()
        chain_resp.json.return_value = [
            {"name": "Sui", "tvl": 1e9, "change_1d": 0}
        ]
        chain_resp.raise_for_status = MagicMock()

        proto_resp = MagicMock()
        proto_resp.json.return_value = {
            "name": "test",
            "currentChainTvls": {"Sui": 50e6},
            "currentTvl": 50e6,
            "category": "Dexes",
            "change_1d": 0,
            "change_7d": 0,
        }
        proto_resp.raise_for_status = MagicMock()

        c.session.get.return_value = proto_resp
        # Override sui_tvl to avoid chain resp confusion
        c.sui_tvl = MagicMock(return_value={
            "tvl_usd": 1e9, "change_1d": 0, "change_7d": 0,
            "fetched_at": "t",
        })

        result = c.collect()
        assert result["source"] == "defillama"
        assert "sui_chain" in result
        assert "protocols" in result
