# Independent v198 native integrity audit

PASS_WITH_DATA_AND_QUOTE_LIMITATIONS

5445 checks; 0 discrepancies. Native 63 policy checks passed in both arms. 28 armed waits: 13 release, 15 cancel, no unclassified terminal.

Reader repaired 13 unquoted-delimiter reason records in memory; skipped zero records; preserved source files.

- Same saved M1/M5 bytes and native line snapshots establish equal observed history and source clocks; they do not validate broker-clock UTC mapping.
- Six generated fallback minutes on 2025-03-27 and 14 mismatched minute bars (1466 tick-price mismatches) prevent a pure-real-tick certificate.
- Wait release Bid at a minute opening is recoverable from the next M1 open; the exact Ask, spread tick path, and intraminute cancellation timing were not logged.
- Source A/B/C are independently corroborated by complete 60-M1 native-price aggregates where available; observer CopyRates checks cover native snapshot sources, not a separately saved full H1 candle stream.
- Nearest geometry is recovered from complete native LINE_AVAILABLE bundles; exact same-family distance ties cannot be ordered by raw ID from the display hash and are accepted only among exact geometric ties.
- The prepared deployment document intentionally retains NATIVE_PENDING; native_completion and agent journals are the post-run evidence.
- The ledger version=1.0 schema and an obsolete inherited H1-efficiency input comment do not change the v1.98 frozen executable policy; ea_version and active includes identify it.
- Engineering integrity is separate from profitability, OOS, multi-symbol robustness, or live readiness. No tester was launched and no EA/source evidence was changed by this audit.
