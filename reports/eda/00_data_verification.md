# M0 data verification (auto-generated)

Generated 2026-12-10T17:46:18.605404+00:00 at commit `0154f0c`.

| Dataset | Rows | Fraud rate | Fraud count |
|---|---|---|---|
| IEEE-CIS train_transaction | 590,540 | 3.4990% | 20,663 |
| PaySim | 6,362,620 | 0.1291% | 8,213 |

IEEE-CIS: 394 transaction columns, 41 identity columns, identity coverage 24.4%, span 182.0 days.

PaySim fraud by type: {'CASH_OUT': 4116, 'TRANSFER': 4097}.

Expectations: ieee_rows_about_590k=True, ieee_fraud_about_3_5pct=True, ieee_no_duplicate_ids=True, paysim_rows_about_6_36M=True, paysim_fraud_about_0_13pct=True, paysim_fraud_only_transfer_cashout=True, interim_ieee_rows_match_raw=True, interim_paysim_rows_match_raw=True
