# SuiSense — Autonomous AI DeFi Intelligence Agent for Sui

> **Sui Overflow 2026 — Track: Agentic Web**

SuiSense is an autonomous **AI agent** that continuously monitors Sui DeFi protocols, detects whale movements and on-chain anomalies, computes a real-time DeFi health score, and anchors every report on-chain via a **SuiRegistry** Move module. Every agent action is recorded on Sui, creating a permanent, auditable AI performance record.

---

## Problem

Sui's DeFi ecosystem is growing rapidly, but participants lack real-time, verifiable intelligence:

- **No anomaly detection.** Large whale movements and TVL shifts go unnoticed until after-the-fact analysis.
- **No verifiable data layer.** Market intelligence is centralised, unauditable, and trust-dependent.
- **No autonomous monitoring.** Users must manually check multiple dashboards across Cetus, Scallop, and other protocols.

---

## Solution

SuiSense introduces an **autonomous, on-chain-verified intelligence agent** for Sui:

```
DeFiLlama API ──┐
Cetus AMM ──────┤
Scallop Lend ───┼──► SuiSense Agent ──► Analysis + Anomaly Detection
Sui RPC ────────┘         │                         │
  (whale scan)            │                         ▼
                          │              SuiRegistry (Move, on-chain)
                          │                         │
                          ▼                         ▼
                   Local JSON Report     Sui Explorer Proof
```

Each cycle the agent:

1. **Collects** live DeFi data from Cetus, Scallop, and DeFiLlama
2. **Scans** recent checkpoints for whale transactions via Sui RPC
3. **Analyses** all data — producing a health score (0-100), anomaly flags, and a structured report
4. **Submits** the report hash on-chain to the SuiRegistry Move module, creating an immutable record
5. **Saves** the full report locally as JSON

---

## Architecture

```
suisense/
├── suisense/
│   ├── collectors/
│   │   ├── base.py            # Shared session factory (retry + backoff)
│   │   ├── defi_llama.py      # Sui chain TVL + protocol data
│   │   ├── cetus.py           # Cetus DEX: TVL, volume, top pools
│   │   ├── scallop.py         # Scallop: lending pools, utilisation rates
│   │   └── whale_tracker.py   # On-chain whale tx detection via Sui JSON-RPC
│   ├── analyzer.py            # 4-component health score + anomaly detection
│   ├── agent.py               # Main autonomous agent loop
│   ├── onchain.py             # SuiRegistry interaction (via TypeScript SDK)
│   └── cli.py                 # CLI: run-once, run-loop, reports, onchain-status
├── move/
│   └── sui_registry/
│       ├── Move.toml
│       └── sources/
│           └── registry.move  # On-chain report registry (Move)
├── scripts/
│   └── submit.mjs             # Sui TypeScript SDK transaction builder
├── tests/                     # 45+ tests, 0 live HTTP calls
├── .github/workflows/ci.yml   # CI on Python 3.11 + 3.12
└── requirements.txt           # Python dependencies
```

### Scoring Model (v1.0)

| Component | Weight | Signal |
|---|---|---|
| TVL momentum | 30% | Sui chain 1-day TVL change |
| Cetus DEX activity | 25% | Volume/TVL ratio |
| Scallop lending health | 25% | Average pool utilisation (optimal ~65%) |
| Whale activity | 20% | Large-tx ratio in recent checkpoints |

### Anomaly Detection

The agent flags two types of anomalies:

- **TVL Shift**: 1-day chain TVL change exceeds +/-5% (medium) or +/-10% (high)
- **Whale Activity**: More than 5 whale transactions (>10,000 SUI) in the scan window

---

## Quickstart

### Prerequisites

- Python 3.11+
- Node.js 18+ (for Sui SDK / on-chain submission)
- Sui CLI (for Move contract publishing)
- A Sui wallet with testnet SUI tokens ([faucet](https://faucet.sui.io/))

### Install

```bash
# Python dependencies
pip install -r requirements.txt

# Node.js / Sui SDK (from project root)
npm install
```

### Configure `.env`

```env
SUI_PRIVATE_KEY=suiprivkey...
SUI_PACKAGE_ID=                # Set after publishing the Move package
SUI_REGISTRY_ID=               # Set after publishing the Move package
SUI_RPC=https://fullnode.testnet.sui.io:443
AGENT_INTERVAL_SEC=3600
WHALE_THRESHOLD_SUI=10000
WHALE_CHECKPOINTS_SCAN=10
```

### Publish Move Contract

```bash
cd move/sui_registry
sui move build
sui client publish --gas-budget 100000000
```

After publishing, note the **Package ID** and the **Registry object ID** from the output and set them in `.env`.

### Run

```bash
# Single cycle — collect, analyse, detect anomalies (dry-run)
python -m suisense run-once

# Single cycle with on-chain submission
python -m suisense run-once --live

# Continuous loop (default 1-hour interval, always live)
python -m suisense run-loop

# List locally saved reports
python -m suisense reports

# Show on-chain report count
python -m suisense onchain-status
```

---

## Smart Contract: SuiRegistry (Move)

Deployed on **Sui Testnet**.

Key functions:

| Function | Description |
|---|---|
| `submit_report(registry, clock, hash, summary, score, protocol)` | Agent submits a new report (onlyAgent) |
| `report_count(registry)` | Total reports stored |
| `set_agent(registry, new_agent)` | Owner updates the authorised agent |

Each report is stored as a shared object and emits a `ReportSubmitted` event — fully verifiable on the Sui explorer.

### Object Model

Unlike EVM contracts, SuiRegistry leverages Sui's **object-centric model**:

- **Registry** — a single shared object tracking the agent address and report count
- **Report** — each report is its own shared object, independently queryable
- **Clock** — uses the system Clock object (`0x6`) for trustworthy timestamps

---

## Sui Chain Details

| Network | RPC | Explorer | Native Token |
|---|---|---|---|
| Sui Mainnet | `https://fullnode.mainnet.sui.io:443` | https://suiscan.xyz/mainnet | SUI |
| Sui Testnet | `https://fullnode.testnet.sui.io:443` | https://suiscan.xyz/testnet | SUI (test) |

**Faucet:** https://faucet.sui.io/

---

## Tests

```bash
python -m pytest tests/ -v
```

45+ tests, 0 live HTTP calls (all mocked). Covers:
- Session factory and retry policy
- All 4 collectors (DeFiLlama, Cetus, Scallop, Whale Tracker)
- Analyzer scoring, anomaly detection, and label mapping

---

## Hackathon Submission

- **Event**: Sui Overflow 2026
- **Track**: Agentic Web
- **Network**: Sui Testnet
- **Prize Pool**: $500,000+

---

## License

MIT
