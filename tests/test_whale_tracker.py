"""Tests for collectors/whale_tracker.py — Sui whale detection."""

from unittest.mock import MagicMock, patch

import pytest

from suisense.collectors.whale_tracker import WhaleTracker, SUI_DECIMALS


class TestRpcCall:
    def test_successful_call(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"jsonrpc": "2.0", "result": "42", "id": 1}
        mock_resp.raise_for_status = MagicMock()

        wt = WhaleTracker(rpc_url="http://test")
        wt.session = MagicMock()
        wt.session.post.return_value = mock_resp

        result = wt._rpc_call("test_method", [])
        assert result == "42"

    def test_rpc_error_raises(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "jsonrpc": "2.0",
            "error": {"code": -1, "message": "fail"},
            "id": 1,
        }
        mock_resp.raise_for_status = MagicMock()

        wt = WhaleTracker(rpc_url="http://test")
        wt.session = MagicMock()
        wt.session.post.return_value = mock_resp

        with pytest.raises(RuntimeError, match="RPC error"):
            wt._rpc_call("test_method", [])


class TestScanWhaleTxs:
    def test_detects_whale_transfer(self):
        wt = WhaleTracker(
            rpc_url="http://test",
            threshold_sui=100,
            checkpoints_to_scan=1,
        )
        wt._get_latest_checkpoint = MagicMock(return_value=10)
        wt._get_checkpoint = MagicMock(return_value={
            "transactions": ["digest1"],
        })
        wt._get_transaction_block = MagicMock(return_value={
            "balanceChanges": [
                {
                    "coinType": "0x2::sui::SUI",
                    "amount": str(500 * 10**SUI_DECIMALS),
                    "owner": {"AddressOwner": "0xabc"},
                }
            ]
        })

        result = wt.scan_whale_txs()
        assert result["whale_count"] == 1
        assert result["whale_txs"][0]["value_sui"] == 500.0

    def test_ignores_small_transfers(self):
        wt = WhaleTracker(
            rpc_url="http://test",
            threshold_sui=1000,
            checkpoints_to_scan=1,
        )
        wt._get_latest_checkpoint = MagicMock(return_value=5)
        wt._get_checkpoint = MagicMock(return_value={
            "transactions": ["d1"],
        })
        wt._get_transaction_block = MagicMock(return_value={
            "balanceChanges": [
                {
                    "coinType": "0x2::sui::SUI",
                    "amount": str(10 * 10**SUI_DECIMALS),
                    "owner": {"AddressOwner": "0xdef"},
                }
            ]
        })

        result = wt.scan_whale_txs()
        assert result["whale_count"] == 0

    def test_empty_checkpoint(self):
        wt = WhaleTracker(rpc_url="http://test", checkpoints_to_scan=1)
        wt._get_latest_checkpoint = MagicMock(return_value=1)
        wt._get_checkpoint = MagicMock(return_value=None)

        result = wt.scan_whale_txs()
        assert result["total_txs"] == 0

    def test_rpc_failure_returns_empty(self):
        wt = WhaleTracker(rpc_url="http://test", checkpoints_to_scan=1)
        wt._get_latest_checkpoint = MagicMock(side_effect=Exception("down"))

        result = wt.scan_whale_txs()
        assert result["whale_count"] == 0
        assert "error" in result


class TestCollect:
    def test_activity_score_calculation(self):
        wt = WhaleTracker(rpc_url="http://test", checkpoints_to_scan=1)
        wt.scan_whale_txs = MagicMock(return_value={
            "whale_count": 2,
            "total_txs": 100,
            "total_value_sui": 50000,
            "whale_txs": [],
            "checkpoints_scanned": 1,
            "checkpoint_range": [0, 0],
            "threshold_sui": 10000,
        })

        result = wt.collect()
        assert result["source"] == "whale-tracker"
        expected_score = min(100, int((2 / 100) * 5000))
        assert result["activity_score"] == expected_score

    def test_collect_keys(self):
        wt = WhaleTracker(rpc_url="http://test", checkpoints_to_scan=1)
        wt.scan_whale_txs = MagicMock(return_value={
            "whale_count": 0, "total_txs": 0, "total_value_sui": 0,
            "whale_txs": [], "checkpoints_scanned": 0,
            "checkpoint_range": [0, 0], "threshold_sui": 10000,
        })

        result = wt.collect()
        for key in ["source", "whale_count", "whale_ratio", "activity_score", "fetched_at"]:
            assert key in result
