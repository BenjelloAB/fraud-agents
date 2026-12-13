# Arbiter design

## Authority
Tools compute scores. The LLM plans and proposes. Code decides what is allowed (guard band) and what a human must see (every HOLD/BLOCK interrupts).

## Fail-safe (degraded mode)
Triggered by a ToolError, an open circuit, a cap, or an unobtainable proposal. The plan stops.

| Situation | Action |
|---|---|
| Risk available, cost-optimal is HOLD/BLOCK | that action |
| Risk available, p_fraud >= elevated threshold, or graph missing on high amount / new entity | HOLD |
| Risk available otherwise | cost-optimal |
| No risk: behavior missing or elevated, or graph missing on high amount / new entity | HOLD |
| No risk otherwise | CHALLENGE |

Thresholds (0.30 elevated, 0.95 high-amount percentile) are **assumptions** to sensitivity-test.

## Guard-band override
The LLM's text argued for the rejected action, so code replaces it with a grounded template.

## Faithfulness and reflection
R1-R5 are code checks. One revision at most, with the action frozen; then the template. R1 matches numbers against any evidence value, so it cannot detect a real number attached to the wrong field.

## Human outcomes
approved: unchanged. rejected: CHALLENGE (or APPROVE via `final_action`). timeout or unknown: CHALLENGE, never an automatic block.

## Operational notes
- `deps.prescreen_fn` must be supplied from train-split statistics; the default treats every entity as unknown with median amount.
- The interrupt trace is logged in `node_flag_pending` because LangGraph re-runs an interrupted node on resume.
- Use `max_parse_retries=0` on the OpenAI-compatible client so all retries are counted against the caps.
