"""
onchain.py — Interact with SuiRegistry Move module on Sui Testnet.

Submits AI-generated market reports on-chain by calling a TypeScript
helper script (scripts/submit.mjs) that uses the official @mysten/sui
SDK.  This mirrors the pattern used in 0G Sentinel (upload.mjs).

When no contract is deployed yet the module gracefully returns a
placeholder so dry-run mode still works.
"""

import json
import os
import subprocess
import logging
from pathlib import Path
from typing import Any

log = logging.getLogger("suisense.onchain")

SUI_TESTNET_RPC = "https://fullnode.testnet.sui.io:443"
SUI_EXPLORER = "https://suiscan.xyz/testnet/tx"

_SCRIPTS_DIR = Path(__file__).parent.parent / "scripts"


class OnChainClient:
    """Submit and query SuiRegistry on Sui Testnet."""

    def __init__(
        self,
        private_key: str | None = None,
        package_id: str | None = None,
        registry_id: str | None = None,
        rpc_url: str | None = None,
    ):
        self.private_key = private_key or os.environ.get("SUI_PRIVATE_KEY", "")
        self.package_id = package_id or os.environ.get("SUI_PACKAGE_ID", "")
        self.registry_id = registry_id or os.environ.get("SUI_REGISTRY_ID", "")
        self.rpc_url = rpc_url or os.environ.get("SUI_RPC", SUI_TESTNET_RPC)

        if not self.private_key:
            raise ValueError("SUI_PRIVATE_KEY not set")
        if not self.package_id:
            raise ValueError(
                "SUI_PACKAGE_ID not set — publish the Move package first"
            )
        if not self.registry_id:
            raise ValueError(
                "SUI_REGISTRY_ID not set — publish the Move package first"
            )

    def submit_report(
        self,
        data_hash: str,
        summary: str,
        sentiment_score: int,
        protocol: str = "all",
    ) -> dict[str, Any]:
        """Submit a report by calling the TypeScript helper."""
        script = _SCRIPTS_DIR / "submit.mjs"
        if not script.exists():
            raise FileNotFoundError(f"submit.mjs not found at {script}")

        env = {
            **os.environ,
            "SUI_PRIVATE_KEY": self.private_key,
            "SUI_PACKAGE_ID": self.package_id,
            "SUI_REGISTRY_ID": self.registry_id,
            "SUI_RPC": self.rpc_url,
            "REPORT_HASH": data_hash,
            "REPORT_SUMMARY": summary[:280],
            "REPORT_SCORE": str(sentiment_score),
            "REPORT_PROTOCOL": protocol,
        }

        try:
            result = subprocess.run(
                ["node", str(script)],
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
            )

            # Script writes JSON to stdout, logs to stderr
            if result.returncode != 0:
                log.error("submit.mjs failed: %s", result.stderr)
                raise RuntimeError(f"submit.mjs exit code {result.returncode}")

            output = result.stdout.strip()
            if not output:
                raise RuntimeError("submit.mjs produced no output")

            data = json.loads(output)
            digest = data.get("digest", "")
            return {
                "digest": digest,
                "status": data.get("status", "unknown"),
                "gas_used": data.get("gasUsed", 0),
                "explorer": f"{SUI_EXPLORER}/{digest}" if digest else "",
            }
        except subprocess.TimeoutExpired:
            raise RuntimeError("submit.mjs timed out after 60s")
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"submit.mjs returned invalid JSON: {exc}")

    def report_count(self) -> int:
        """Query the registry for report count (placeholder)."""
        # Full implementation requires reading on-chain state via Sui SDK.
        # For now returns -1 to indicate "not yet queried".
        log.info("report_count() not yet implemented for Sui — use CLI")
        return -1
