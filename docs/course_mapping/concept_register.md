# Concept register

# Part 2 — Course concepts: used (where, how, why) and not used (why)

> Mapping of every course concept to where it is applied and why. Keep it synchronized with what is truly built: if you do not implement something, move it to 2.5 and say so honestly in the defense. The status-level view (USED / USED-LITE / MEASURED / NOT USED) is in **Part 8**; copy these tables into `docs/course_mapping/concept_register.md` in M0.


## 2.1 Sessions 1–2: workflows, autonomy, decomposition, reflection

| Concept | Where applied in Project 35 | Justification (one sentence for the defense) |
|---|---|---|
| Agentic workflow (multi-step, multi-call, monitored by tools/humans) | Whole system: plan → specialists → risk → decision → human check | A single zero-shot classifier cannot combine behavior, graph and cost reasoning with an audit trail. |
| LLM = probabilistic, tools = deterministic | Scores, SHAP, graph metrics, costs are all tools; LLM only plans, merges, explains | Fraud is regulated: numbers must be reproducible and testable. |
| LLM as a function with a contract | Every LLM call has typed input/output (Plan, Decision) validated by pydantic | Enables mechanical checking and alignment evaluation. |
| Autonomy spectrum | **Semi-autonomy**: Arbiter chooses the plan from a closed registry; code fixes guardrails; humans approve irreversible actions | Regulated, high-stakes domain → enterprise-grade level, not high autonomy. |
| Fundamental law (quality vs latency/cost) | Measured: tokens/case, latency, LLM cost per 1,000 cases; adaptive plans skip graph for low-risk known entities | We must justify the LLM cost against the rule-based policy. |
| Three advantages: performance, speed (parallelism), modularity | Performance: ablation graph vs no-graph; Speed: Behavior and Graph agents run in parallel (independent); Modularity: strong model for the Arbiter, cheap model for specialist explanations | Each is measured in M10. |
| Decomposition (queen skill) | The project is decomposed into 3 specialist evidence streams + arbiter; each LLM step has one job | Shorter contexts, evaluable in isolation. |
| Binary rubric for subjective judgment | **Justification faithfulness** scored with closed 0/1 criteria (see M7 and M10): every claim maps to an evidence field; action consistent with guard band; no invented facts; mentions top-3 drivers | "Rate 1–10" is unstable; summed binary checks are reproducible. |
| Execution trace + code-based evaluation | Trace JSONL; scripts compute plan-validity rate, tool-call correctness, retries, step counts | Evaluate workflows by analysing traces, not by reading outputs. |
| Reflection with an external signal | Arbiter drafts justification → **deterministic faithfulness checker (tool)** → one revision if it fails | External signal beats pure self-critique; capped at 1 revision (test-time compute under control). |
| Few-shot (format, not truth) | 2–3 example plans in the Arbiter prompt to stabilize plan format | Few-shot fixes format/style; facts always come from tools. |
| Objective vs subjective evaluation | Objective: model metrics, costs, plan validity. Subjective: justification quality → binary rubric | Matches the course rule. |

## 2.2 Session 3: tool use, structured output, loops, sandbox

| Concept | Where applied | Justification |
|---|---|---|
| Tool use / function calling loop | Specialists call typed tools (history, graph queries, model scoring); orchestrator executes and returns results | The LLM cannot compute or query; tools can. |
| Orchestrator ⊂ observability layers | LangGraph app = orchestrator; Langfuse/JSONL traces = observability; tool registry per agent | Mirrors the nested-circles architecture of the course. |
| Capability registry | `src/agents/registry` lists agents and their closed tool lists | Registry bounds what can happen. |
| LLM stateless → resend history | History trimmed to *evidence objects*, not raw dialogs; token budget enforced | Controls cost growth. |
| Constrained decoding / structured output | Plan and Decision requested as JSON schema outputs where the provider supports it | Guarantees form. |
| Pydantic validation: **form not truth** | Plan validated (Literal agent names); business checks in code (must end with arbiter_decide; risk before decide; no decision on unseen entity without behavior step; action inside guard band) | Exactly the course's limit statement. |
| SDK: types = filter, docstring = prompt | Every tool has type hints and a precise docstring; invalid args rejected before execution | Docstring quality drives tool choice. |
| Loops and errors: max turns, circuit breaker | Max 6 plan steps, max 1 extra graph query, breaker after 3 consecutive tool failures or 2 identical failed calls, timeouts | Unbounded loops are the main operational risk. |
| Code interpreter + sandbox (4 vectors) | Code-as-Action analytics tool in Docker sandbox: no network, read-only data mount, CPU/mem/time limits, destroyed after use | Untrusted execution, prompt injection, exfiltration, host rewrite all addressed. |

## 2.3 Session 4: MCP

| Concept | Where applied | Justification |
|---|---|---|
| m×n → m+n | Fraud tools exposed once as 2 MCP servers; reusable by Arbiter host, dashboard, any other host | Reuse without per-host connectors. |
| Host / client / server | LangGraph app = host; one MCP client per server; servers: `fraud-graph`, `txn-store` | Direct course vocabulary. |
| Primitives (who decides?) | **Tools** (LLM): `get_entity_history`, `graph_neighborhood`, `component_stats`. **Resources** (host app): cost matrix, policy text, graph schema. **Prompts** (user): `/explain_case`, `/review_case` for analysts | Least privilege by construction. |
| `tools/list`, `tools/call` | Orchestrator discovers then calls; errors via `is_error` in result | Verified in an integration test. |
| Transports | **stdio** for local dev/tests; **Streamable HTTP** for the Docker deployment | Legacy HTTP+SSE not used (deprecated, fragile). |
| Stateless revision 2026-07-28 | Servers designed stateless: each call self-contained; state (e.g., snapshot_id, case_id) passed explicitly as arguments | Stateless protocol ≠ stateless application: state lives in the app. |
| Security: MCP standardizes plugging, not trust | Read-only DB user, parameterized Cypher, clamped hops, LIMIT, timeouts; tool descriptions reviewed (anti tool-poisoning); no token passthrough; local servers only in the demo | Applies the incidents listed in the course (tool poisoning, etc.). |

> Verify the exact SDK API and the 2026-07-28 details against the current MCP spec before coding.

## 2.4 Session 5: planning, Code as Action, multi-agent

| Concept | Where applied | Justification |
|---|---|---|
| Dynamic planning (2 phases) | Arbiter Phase A generates the plan; Phase B executes step by step; outputs forwarded | Same agent, different plan per case (low-risk known entity vs suspicious cluster). |
| Registry bounds the plan space | Arbiter sees an **agent registry** (3 specialists + decide) | Plan cannot invent tools. |
| JSON plan + pydantic v2 (`Literal`) | Plan schema in `common/schemas` | Course pattern verbatim. |
| Failed step stops the plan | A failed specialist ⇒ no silent continuation; fallback = CHALLENGE or HOLD with reason | Avoid propagating wrong data. |
| Irreversible steps need confirmation | BLOCK/HOLD → LangGraph `interrupt` → analyst approves/rejects | Blocking a card is irreversible. |
| Form guaranteed, meaning not | Business-rule validator + **guard band** that bounds the LLM's action by expected-cost thresholds | Explicitly demonstrates the limit. |
| Code as Action | Optional analytics tool: LLM writes pandas code to answer ad-hoc questions about case history (e.g., fraud share of a device cluster last week) | JSON for business actions, code for analytics; sandboxed. |
| Sealed contexts, specialized personas | Each specialist sees only its inputs and tools; Graph agent never sees behavioral prompts; Arbiter never runs raw queries | Reduces context saturation and instruction interference. |
| Topologies | **Supervisor (star) = chosen**. **Linear chain** = ablation baseline. **Mesh** = optional guarded ablation | Governance choice: audited, regulated → supervisor. |
| Guardrails | Step cap, token budget, stop criterion, full logging, repetition detection | Required for any loop/debate. |
| Agent registry planning (marketing manager example) | Same pattern: Arbiter = manager producing agent plan | Direct analogy for the report. |

---

## 2.5 Course concepts NOT used (why)

| Concept | Status | Why not (defense wording) |
|---|---|---|
| High autonomy (LLM decides all steps, no orchestration) | Rejected | Fraud is regulated and auditable; hardest to design, test and secure. |
| Low autonomy only (fixed pipeline) | Rejected as final design, **kept as baseline** (linear chain and rule-based policy ablations) | We want adaptivity (skip graph for known entities) but need a control reference. |
| Zero-shot non-agentic | Used only as baseline (plain LightGBM) | Needed to prove what agents add. |
| Internal reflection only (LLM critiques itself) | Not used | Replaced by external-signal reflection (deterministic faithfulness checker). |
| Mesh topology | Optional ablation only, with guardrails | n(n−1)/2 channels (3 specialists + arbiter = 6), stochastic, token-expensive; unfit for audited decisions. |
| Deep hierarchy | Not used | Only 3 specialists; a second layer would add latency/calls with no context saturation to solve. Listed as extension (graph team: community, centrality, similarity sub-agents). |
| Linear chain | Ablation baseline | Cannot backtrack, cannot skip steps adaptively. |
| HTTP+SSE transport (legacy) | Not used | Deprecated and fragile (POST ↔ stream coupling). |
| MCP Sampling / Roots / Logging | Not used | Deprecated in 2026-07-28; Sampling out of syllabus. |
| MCP elicitation / `input_required` | Not used | Human interaction is handled by LangGraph `interrupt` in the Arbiter, not by servers asking users. |
| MCP Tasks/long-running extension | Not used | All tools respond in seconds; heavy GDS jobs (Louvain on full graph) are offline batch. |
| OAuth 2.1 + Resource Indicators | Documented, not implemented | Local/lab deployment; stated as production requirement. |
| Code as Action as core | Optional, analytics only | Business actions must be auditable JSON; code only for ad-hoc analytics, sandboxed. |
| Trusting free-text fields | Never | Indirect prompt injection vector; treated as untrusted data and tested. |
| Model scaling / HumanEval-style claims | Not used | Our performance claim is architectural (ablations), not benchmark-based. |

## 2.6 Likely defense questions (prepare one-minute answers)

1. *Why a supervisor and not a mesh?* Governance, traceability, bounded cost; mesh measured as ablation.
2. *What does the LLM add vs the rule-based cost policy?* Adaptive plans, evidence reconciliation, explanations; measured honestly (if it only adds explanations, say so).
3. *Why does validation not guarantee correctness?* Form vs meaning; business validator and guard band.
4. *Why is the LLM not allowed to compute scores?* Probabilistic vs deterministic; reproducibility; testability.
5. *How do you avoid leakage in graph features?* Snapshots + label delay + leakage test.
6. *Why MCP if you can call Python directly?* Reusability (m+n), least privilege primitives; optional layer; cost measured.
7. *Which sandbox protections?* No network, read-only mount, resource limits, destroyed after use (4 vectors).
8. *Why PaySim and IEEE-CIS?* Real tabular behavior vs synthetic money-flow graph; limits stated.
9. *What if the human is wrong or slow?* Selective labels, delay modeling, SLA in demo.
10. *What is the cost of agentic?* Tokens/latency measured; adaptive plan skipping.

---


# Part 8 — Course-concept coverage matrix (what we used, what we did not, and why)

> **Purpose.** You will be asked *which concepts you applied and why you did not apply the others*. Keep this table updated at the end of each module (`docs/course_mapping/concept_register.md`). Status values: **USED** (core), **USED-LITE** (limited/optional scope), **MEASURED** (implemented as a comparison), **NOT USED** (justified). Statuses marked ⚠ depend on your decisions D-09/D-10/D-17/D-18; update after deciding.

## 8.1 Sessions 1–2 — Agentic workflows

| Concept | Status | Where (module / file) | Why used / why not |
|---|---|---|---|
| Workflow = engineered system, tested like software | USED | M0 (tests/Makefile), all | Fraud is regulated and audited; reliability over novelty |
| LLM probabilistic vs tools deterministic | USED (core principle) | M2, M4, M5, M7 | "LLM never computes scores": scores must be reproducible and testable |
| Agentic workflow definition (multi-step, multi-call, monitored) | USED | M7 | Arbiter = several steps + LLM calls + human/tool monitoring |
| Autonomy spectrum | USED — **semi-autonomous** | M7, `arbiter_design.md` | LLM chooses the plan within a closed registry; code fixes guard band; high autonomy rejected (irreversible actions, regulation) |
| Fundamental law (quality ↑ ⇒ latency/cost ↑) | MEASURED | M10 (A3, A5) | Tokens/latency/cost per 1,000 cases reported |
| Performance / speed / modularity advantages | MEASURED / USED | M10; M7 parallel specialists; M6 isolated agents | Ablations quantify performance; parallel Behavior+Graph; cheap model possible for specialists |
| Decomposition ("queen skill") | USED | whole architecture | Fraud decision split into behavior / graph / risk / arbitration |
| Objective vs subjective evaluation → tools vs LLM | USED | M5 (objective), M7 (justification) | Numeric risk = code; justification quality = rubric |
| Binary rubric (0/1 criteria summed by code) | USED | M7 step 8, M10 | Reproducible faithfulness score instead of "rate 1–10" |
| Execution trace + code analysing traces | USED | M0 schema, M7 tests, M10 | Trace-based tests (plan before execution, risk before decision, interrupt on HOLD/BLOCK) |
| Human-in-the-loop | USED (core) | M7, M11 | HOLD/BLOCK are irreversible and adverse to customers |
| Reflection pattern (generator→critic→revise) | USED-LITE ⚠ (D-18) | M7 step 8 | Single bounded critique pass using the faithfulness checker as **external signal**; free multi-round self-critique rejected (cost, little gain on structured output) |
| Zero-/one-/few-shot prompting | USED | M7 planner prompt | Few-shot stabilizes **plan format**, not truth (tools provide truth) |
| Test-time compute | DISCUSSED | M7/M10 | Only one critique pass and bounded backtracking; no large sampling because latency matters in payments |
| Case studies (CSV→chart, NL→SQL DB agent) | NOT USED directly | — | Echoed only as principle: we forbid LLM-generated SQL/Cypher against the graph (parameterized tools) |

## 8.2 Session 3 — Tool use, function calling, sandbox

| Concept | Status | Where | Why used / why not |
|---|---|---|---|
| Tool use / capability registry | USED (core) | M6 registry | Closed tool lists bound what each agent can do |
| Nested circles: LLM ⊂ orchestrator ⊂ observability | USED | M0 trace schema, M7 LangGraph, M11 trace viewer | Architecture mirrors the course diagram |
| Function-calling loop; stateless LLM (history resent) | USED | M6 LLM client, M8 | Token accounting; memory kept outside the LLM |
| Structured output / constrained decoding (form ≠ truth) | USED where provider supports it | M6–M7 | Guarantees form; meaning checked by business validator + guard band |
| Tool schemas from types + docstring = prompt | USED | M2, M4, M5, M9 | Typed args are an automatic filter; docstrings reviewed as prompts |
| Loops/errors; max turns; circuit breaker | USED | M6 breaker, M7 guardrails, M10 failure study | Unbounded retries are dangerous; thresholds set in config (course thresholds unspecified → documented choice) |
| Code interpreter + sandbox (4 vectors) | USED-LITE ⚠ (D-09) | M9 Part B | In scope only if Code as Action is built; otherwise justified as "no LLM-generated code runs in the system" |
| Observability tooling (LangSmith/Langfuse/OTel) | USED-LITE ⚠ (D-16) | M0, M10 | Own JSONL trace schema is enough; hosted tracing optional |

## 8.3 Session 4 — MCP

| Concept | Status | Where | Why used / why not |
|---|---|---|---|
| m×n → m+n connectors | DISCUSSED / USED-LITE ⚠ (D-10) | M9 Part A | Only two tool servers; benefit small at this scale but demonstrates reuse |
| Host / client / server roles | USED-LITE ⚠ | M9 | LangGraph app = host; one client per server |
| Tools / Resources / Prompts ("who decides") | USED-LITE ⚠ | M9 | Tools = graph/txn queries; Resources = cost matrix, policy, case template; Prompts = `/explain_case` |
| `tools/list`, `tools/call`; docstring = prompt; types = filter | USED-LITE ⚠ | M9 | Same mechanics as M6 tools |
| stdio vs Streamable HTTP | USED-LITE ⚠ | M9 | stdio dev, Streamable HTTP demo |
| HTTP+SSE legacy transport | NOT USED | — | Deprecated, fragile (POST↔stream linkage), does not scale |
| Stateless revision (2026-07-28), `input_required`, cacheable lists | DISCUSSED | M9 note | Verify against current spec; our application state is explicit ids (case_id), so stateless protocol fits |
| Elicitation, Tasks, Sampling | NOT USED | — | Human approval handled by LangGraph `interrupt`; sampling deprecated/out of syllabus |
| Security: poisoning, CVE incidents, OAuth 2.1, no token passthrough | USED (as controls) | M9 step 5, M10 injection suite | MCP standardizes plugging, **not trust**: read-only user, hashed descriptions, allow-list |

## 8.4 Session 5 — Planning, Code as Action, multi-agent

| Concept | Status | Where | Why used / why not |
|---|---|---|---|
| Dynamic planning (plan generation then step-by-step execution) | USED (core) | M7 Phases A/B | Needed to skip the graph step for low-risk known entities and to add extra investigation for gray-zone cases |
| Registry bounds the plan space (agent registry) | USED | M6 registry, M7 | Plan steps limited to 4 agent names |
| JSON plan + pydantic v2 + `Literal`; ValidationError fed back | USED | M7 | Auditable, validable, confirmable plans |
| Form vs meaning → business checks in code | USED (core) | M5 guard band, M7 validators, A6 | Valid plan ≠ sensible plan; code enforces meaning |
| Failed step stops the plan | USED | M7 step 6 | Fail-safe policy + human escalation |
| Irreversible steps need human confirmation | USED (core) | M7 step 9, M11 | HOLD/BLOCK only after approval |
| Code as Action | USED-LITE / MEASURED ⚠ (D-09) | M9 Part B, A7 | JSON for actions with side effects, code for analytics; never allowed to trigger actions |
| Tool explosion (25 calls vs 1 script) | MEASURED ⚠ | M9 | Our analytic benchmark reproduces the argument |
| Multi-agent: sealed contexts, personas, instruction interference | USED (core) | M6 sealed-context tests | Behavior vs graph agents never share fields |
| Topology: **supervisor (star)** | USED (core) | M7 | Regulated, auditable, backtracking and arbitration needed |
| Topology: linear chain | MEASURED (baseline) | M7 step 14, A3 | Shows what control we gain/lose |
| Topology: deep hierarchy | NOT USED | — | Only 3 specialists; extra levels add latency/calls with no context-saturation benefit |
| Topology: mesh (n(n−1)/2 channels) | NOT USED by default ⚠ (D-17) | optional variant | Stochastic, token-expensive, loop risk; unacceptable for payments. If built: turn cap, token budget, stop criterion, repetition detection, full logging |
| Guardrails (turn/step caps, token budget, stop criterion, logging) | USED | M7 step 10 | "More autonomy requires more framing, not less" |

## 8.5 Additional "not used / used only as baseline" items (from the original plan)

| Concept | Status | Why (defense wording) |
|---|---|---|
| Zero-shot, non-agentic prediction | USED as baseline only | The plain calibrated LightGBM (M1) is what proves what the agents add |
| Low autonomy only (fixed pipeline) | Rejected as final design, **kept as baseline** | Linear-chain variant (A3) and rule-based policy (A5) are the control references; we want adaptivity (skip graph for low-risk known entities) |
| Internal reflection only (LLM critiques itself) | NOT USED | Replaced by external-signal reflection: the deterministic faithfulness checker |
| Trusting free-text fields | NEVER | Indirect-prompt-injection vector; free text is excluded from prompts, tested in M10 |
| Model-scaling or benchmark-style claims | NOT USED | Our performance claim is architectural (ablations), not benchmark-based |
| OAuth 2.1 + Resource Indicators | DOCUMENTED, not implemented | Local/lab deployment; stated as a production requirement |

## 8.6 Prepared one-line answers for "why not X?"
- **Why not high autonomy / mesh?** Irreversible, regulated decisions need predictability, traceability and bounded cost; mesh is stochastic with unbounded token risk.
- **Why not a deep hierarchy?** Three specialists do not saturate a manager's context; extra layers add latency and calls.
- **Why not let the LLM score risk?** Probabilistic outputs are not reproducible or calibrated; tools are testable (S1–2).
- **Why not rely on pydantic/constrained decoding alone?** They guarantee form, not meaning (S3, S5); hence validators + guard band.
- **Why not LLM-generated Cypher/SQL?** Untrusted, unbounded, injection-prone; parameterized, clamped, read-only tools instead (S3/S4).
- **Why (not) MCP / Code as Action?** Answer from `docs/decisions/m9_mcp_codeaction_justification.md`; stress least privilege and sandbox if used, scope reduction if not.
- **Why not free reflection loops?** Cost/latency without an external signal; we use one bounded critique with the faithfulness checker as external signal (S1–2).
- **Further defense questions** (10 more, with answers): see **Part 2.6**.

---

