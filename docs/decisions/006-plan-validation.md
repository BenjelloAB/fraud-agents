# 006 - Two-layer plan validation

- **Layer 1 (form):** pydantic `Plan`: known tool names, 1..6 steps, no extra fields.
- **Layer 2 (meaning):** `validate_plan`, Rules 1-6 from the M7 spec.
- **Retry (D-14):** the exact error list goes back to the LLM, at most 2 retries, then the fixed safe plan and a `fallback` trace.

**Additions to the spec**
- Rule 7: every `graph_detector` step precedes `risk_evaluator`, otherwise the extra evidence is never scored.
- The fallback plan drops `graph_detector` when the case has no snapshot (the spec's fixed plan would break Rule 4).

**Known limit.** The rules do not force a graph step for new-entity or high-amount cases. The planner prompt asks for it, but the LLM may skip it. `first_try_plan_valid` measures format compliance, not planning quality.
