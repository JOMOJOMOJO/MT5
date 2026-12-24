# Wave33 v2.03 native integrity audit

Overall: **FAIL_CONTROL_ECONOMIC_REPRODUCTION**. Engineering: **PASS_WITH_EVIDENCE_LIMITATIONS**.

- Full annual2pass native optimization completed, all347 positions closed per arm. Frozen72 artifacts and old211 protected assets checked.
- 13221 checks. Engineering errors: 0; control gate failures: 1.
- OFF vs previousRR1: same694 deal prices/times/types/reasons and347 setup IDs. 17 rows differ: {'swap': 11, 'volume': 6, 'commission': 3, 'profit': 3}.
- Cash difference: swap -10.82, price-profit +0.71, commission +0.18, fee +0.00; net -9.93USD.
- Eleven realized swap differences occur at unchanged volume/time/price; three later position sizes differ. Cost drift then balance sizing is consistent with the data. Direct native swap-rate metadata was not captured, so exact rates/cause remain unproved.
- CapON native target/source/SL invariants, fixed geometry and broker confirmations checked independently. Quote at close request is not in sidecar; actual exit beyond target does not prove intratick trigger sequence.
- CapON recorded26 close attempts, all rejected as Market closed on two positions. All positions eventually closed; do not interpret eventual native exits as accepted market-close attempts.

The original hard gate is retained. Current ON/OFF financial figures can only be quarantined descriptive evidence, not adoption or independent profitability validation. No rerun, compile or parameter changes occurred.

Detailed counts, failed gate, all17 changed rows and limitations: [JSON](integrity_audit.json).
