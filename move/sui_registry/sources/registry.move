/// SuiRegistry — On-chain registry for SuiSense AI agent intelligence reports.
///
/// Deployed on Sui Testnet.  The agent submits hashed market-intelligence
/// reports with a health score (0-100).  Reports are stored as shared
/// objects so anyone can read them on the explorer.
///
/// Architecture
/// ~~~~~~~~~~~~
/// - `Registry` (shared) — bookkeeping: owner, authorised agent address,
///   monotonic report counter.
/// - `Report` (shared) — one per submission, contains the data hash,
///   summary text, score, and protocol tag.
/// - `ReportSubmitted` (event) — emitted on every submission for indexing.

module sui_registry::registry {
    use std::string::{Self, String};
    use sui::event;

    // ── Errors ──────────────────────────────────────────────────────
    const ENotOwner: u64 = 0;
    const ENotAgent: u64 = 1;
    const EInvalidScore: u64 = 2;

    // ── Objects ─────────────────────────────────────────────────────

    /// Central bookkeeping object (shared).
    public struct Registry has key {
        id: UID,
        owner: address,
        agent: address,
        report_count: u64,
    }

    /// Individual report (shared, readable by anyone).
    public struct Report has key, store {
        id: UID,
        report_id: u64,
        timestamp_ms: u64,
        data_hash: String,
        summary: String,
        sentiment_score: u8,
        protocol: String,
        agent: address,
    }

    // ── Events ──────────────────────────────────────────────────────

    public struct ReportSubmitted has copy, drop {
        report_id: u64,
        agent: address,
        sentiment_score: u8,
        data_hash: String,
    }

    public struct AgentUpdated has copy, drop {
        previous: address,
        next: address,
    }

    // ── Constructor ─────────────────────────────────────────────────

    /// Create a new Registry. Called once at package publish.
    fun init(ctx: &mut TxContext) {
        let registry = Registry {
            id: object::new(ctx),
            owner: ctx.sender(),
            agent: ctx.sender(),  // deployer is the initial agent
            report_count: 0,
        };
        transfer::share_object(registry);
    }

    // ── Agent operations ────────────────────────────────────────────

    /// Submit a new intelligence report. Only the authorised agent may call.
    public entry fun submit_report(
        registry: &mut Registry,
        clock: &sui::clock::Clock,
        data_hash: vector<u8>,
        summary: vector<u8>,
        sentiment_score: u8,
        protocol: vector<u8>,
        ctx: &mut TxContext,
    ) {
        assert!(ctx.sender() == registry.agent, ENotAgent);
        assert!(sentiment_score <= 100, EInvalidScore);

        let report_id = registry.report_count;
        registry.report_count = report_id + 1;

        let report = Report {
            id: object::new(ctx),
            report_id,
            timestamp_ms: clock.timestamp_ms(),
            data_hash: string::utf8(data_hash),
            summary: string::utf8(summary),
            sentiment_score,
            protocol: string::utf8(protocol),
            agent: ctx.sender(),
        };

        event::emit(ReportSubmitted {
            report_id,
            agent: ctx.sender(),
            sentiment_score,
            data_hash: string::utf8(data_hash),
        });

        transfer::share_object(report);
    }

    // ── Owner operations ────────────────────────────────────────────

    /// Update the authorised agent address.
    public entry fun set_agent(
        registry: &mut Registry,
        new_agent: address,
        ctx: &mut TxContext,
    ) {
        assert!(ctx.sender() == registry.owner, ENotOwner);
        event::emit(AgentUpdated {
            previous: registry.agent,
            next: new_agent,
        });
        registry.agent = new_agent;
    }

    /// Transfer ownership.
    public entry fun transfer_ownership(
        registry: &mut Registry,
        new_owner: address,
        ctx: &mut TxContext,
    ) {
        assert!(ctx.sender() == registry.owner, ENotOwner);
        registry.owner = new_owner;
    }

    // ── Read helpers (for SDK / CLI queries) ────────────────────────

    public fun report_count(registry: &Registry): u64 {
        registry.report_count
    }

    public fun report_score(report: &Report): u8 {
        report.sentiment_score
    }

    public fun report_hash(report: &Report): String {
        report.data_hash
    }

    public fun report_summary(report: &Report): String {
        report.summary
    }
}
