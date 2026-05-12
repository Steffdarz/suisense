/**
 * submit.mjs — Submit a SuiSense report on-chain via the Sui TypeScript SDK.
 *
 * Called by the Python agent as a subprocess.  Reads env vars set by
 * onchain.py, builds a Move call transaction, signs it, and prints
 * the result as a single JSON line to stdout.  All diagnostics go to
 * stderr so the Python caller can JSON.parse(stdout) cleanly.
 *
 * Required env:
 *   SUI_PRIVATE_KEY   — Ed25519 secret key (suiprivkey… or hex)
 *   SUI_PACKAGE_ID    — Published package object ID
 *   SUI_REGISTRY_ID   — Shared Registry object ID
 *   REPORT_HASH       — SHA-256 hex hash of the report body
 *   REPORT_SUMMARY    — ≤280-char summary string
 *   REPORT_SCORE      — 0-100 integer sentiment score
 *   REPORT_PROTOCOL   — protocol tag (default "all")
 *
 * Optional env:
 *   SUI_RPC           — RPC URL (default: testnet fullnode)
 */

import { getFullnodeUrl, SuiClient } from "@mysten/sui/client";
import { Transaction } from "@mysten/sui/transactions";
import { Ed25519Keypair } from "@mysten/sui/keypairs/ed25519";

const log = (...a) => console.error("[submit]", ...a);

// ── Read env ────────────────────────────────────────────────────────
const {
  SUI_PRIVATE_KEY,
  SUI_PACKAGE_ID,
  SUI_REGISTRY_ID,
  SUI_RPC,
  REPORT_HASH,
  REPORT_SUMMARY,
  REPORT_SCORE,
  REPORT_PROTOCOL = "all",
} = process.env;

if (!SUI_PRIVATE_KEY || !SUI_PACKAGE_ID || !SUI_REGISTRY_ID) {
  log("Missing required env vars (SUI_PRIVATE_KEY, SUI_PACKAGE_ID, SUI_REGISTRY_ID)");
  process.exit(1);
}

// ── Keypair ─────────────────────────────────────────────────────────
let keypair;
try {
  keypair = Ed25519Keypair.fromSecretKey(SUI_PRIVATE_KEY);
} catch {
  // Fallback: try parsing as raw hex (64-char private key)
  const bytes = Uint8Array.from(Buffer.from(SUI_PRIVATE_KEY.replace(/^0x/, ""), "hex"));
  keypair = Ed25519Keypair.fromSecretKey(bytes);
}
log("Sender:", keypair.getPublicKey().toSuiAddress());

// ── Client ──────────────────────────────────────────────────────────
const rpc = SUI_RPC || getFullnodeUrl("testnet");
const client = new SuiClient({ url: rpc });

// ── Build tx ────────────────────────────────────────────────────────
const tx = new Transaction();

// 0x6 is the well-known shared Clock object on Sui
tx.moveCall({
  target: `${SUI_PACKAGE_ID}::registry::submit_report`,
  arguments: [
    tx.object(SUI_REGISTRY_ID),           // &mut Registry
    tx.object("0x6"),                      // &Clock
    tx.pure.vector("u8", new TextEncoder().encode(REPORT_HASH)),
    tx.pure.vector("u8", new TextEncoder().encode(REPORT_SUMMARY.slice(0, 280))),
    tx.pure.u8(Number(REPORT_SCORE)),
    tx.pure.vector("u8", new TextEncoder().encode(REPORT_PROTOCOL)),
  ],
});

// ── Sign & execute ──────────────────────────────────────────────────
try {
  const result = await client.signAndExecuteTransaction({
    signer: keypair,
    transaction: tx,
    options: { showEffects: true },
  });

  const status = result.effects?.status?.status ?? "unknown";
  const gasUsed =
    Number(result.effects?.gasUsed?.computationCost ?? 0) +
    Number(result.effects?.gasUsed?.storageCost ?? 0);

  const out = {
    digest: result.digest,
    status,
    gasUsed,
  };

  // stdout — single JSON line for the Python caller
  console.log(JSON.stringify(out));
  log("Success:", result.digest, `(${status})`);
} catch (err) {
  log("Transaction failed:", err.message ?? err);
  process.exit(1);
}
