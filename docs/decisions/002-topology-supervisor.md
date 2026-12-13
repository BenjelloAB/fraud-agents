# 002 - Topology: supervisor

**Decision.** One central `arbiter_router` dispatches sealed specialists; specialists never talk to each other.

**Why.** Guardrails, fail-stop and tracing live in one place; each specialist sees only its own typed card; the plan can skip the graph step for low-risk known entities.

**Alternatives.**
- Linear chain (`variants/linear_chain.py`): simpler and needs one LLM call less, but cannot skip or repeat steps. Kept as the A3 baseline.
- Mesh: more calls, harder termination and auditing. Not implemented.

**Consequence.** A3 must measure whether dynamic planning is worth the extra LLM call. No benefit is assumed here.
