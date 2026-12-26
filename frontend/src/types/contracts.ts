/** Mirrors src/contracts/schemas.py. Wrapper types follow src/api/schemas.py (UI_SPEC Appendix A, reconciled). */
export type DatasetName = "ieee" | "paysim";
export type DatasetTag = "ieee" | "paysim_with_balances" | "paysim_without_balances";
export type ActionName = "APPROVE" | "CHALLENGE" | "HOLD" | "BLOCK";
export type ToolName = "behavior_analyst" | "graph_detector" | "risk_evaluator" | "arbiter_decide" | "retrieve_similar_cases";
export type SuspiciousPattern = "none" | "shared_device_ring" | "mule_chain" | "hub";
export type DecisionStatus = "ok" | "degraded" | "pending_human";
export type HumanOutcome = "approved" | "rejected" | "timeout_challenge";
export type LlmMode = "fake" | "cached" | "live";
export type Retriever = "feature_knn" | "graph_neighborhood" | "hybrid";
export const ACTIONS: readonly ActionName[] = ["APPROVE", "CHALLENGE", "HOLD", "BLOCK"];
export const HUMAN_ACTIONS: readonly ActionName[] = ["HOLD", "BLOCK"];
export const SUPERVISOR_NODES = ["node_plan", "arbiter_router", "node_behavior", "node_graph", "node_risk",
  "node_memory", "node_decide", "node_failsafe", "node_flag_pending", "node_human_interrupt", "node_finalize"] as const;
export type SupervisorNode = (typeof SUPERVISOR_NODES)[number];

export interface Case {
  case_id: string; dataset: DatasetName; transaction_id: string; entity_id: string;
  counterparty_id: string | null; amount: number; event_time: number; snapshot_id: string | null;
  normalized_categoricals: Record<string, string | number | boolean | null>;
  raw_features_ref: string | null; untrusted_free_text: Record<string, string>;
}
export interface BehaviorEvidence {
  entity_id: string; has_history: boolean; velocity_1h: number; velocity_24h: number; velocity_7d: number;
  amount_zscore: number | null; amount_ratio_to_max: number | null; new_device: boolean; new_email: boolean;
  new_address: boolean; time_since_last_tx: number | null; unusual_hour: boolean;
  top_shap_features: [string, number][]; anomaly_score: number; behavior_prob: number;
  data_quality_flags: string[]; as_of_time: number;
}
export interface GraphEvidence {
  entity_id: string; entity_is_new: boolean; component_id: string | null; component_size: number;
  component_fraud_ratio: number; community_id: string | null; community_fraud_rate: number;
  hops_to_known_fraud: number | null; known_fraud_neighbors_1hop: number; known_fraud_neighbors_2hop: number;
  pagerank: number; in_degree: number; embedding_similarity_to_fraud: number | null;
  suspicious_pattern: SuspiciousPattern; snapshot_id: string; as_of_time: number;
}
export interface RiskAssessment {
  p_fraud: number; mode: "full" | "behavior_only"; expected_cost_by_action: Record<ActionName, number>;
  cost_optimal_action: ActionName; cost_margin_to_second_best: number; top_shap_features: [string, number][];
  shap_by_family: Record<string, number>; model_version: string; cost_matrix_version: string;
}
export interface Step { step: number; description: string; tool: ToolName; args: Record<string, unknown>; }
export interface Plan { plan_id: string; plan: Step[]; }
export interface Decision {
  action: ActionName; cited_evidence_fields: string[]; justification: string; override_flag: boolean;
  override_reason: string | null; human_required: boolean; human_outcome: HumanOutcome | null;
  status: DecisionStatus; prompt_version: string; plan_id: string | null; trace_id: string | null;
}
export interface SimilarCaseItem {
  case_id: string; similarity: number; label: "fraud" | "legit" | "unknown"; action: ActionName;
  time_bucket: string; matched_fields: string[]; quoted_analyst_note: string | null;
}
export interface SimilarCasesCard { as_of_time: number; retriever: Retriever | (string & {}); items: SimilarCaseItem[]; }
export interface CaseRecord {
  case_id: string; dataset: DatasetName; transaction_id: string; entity_id: string; event_time: number;
  decision_time: number; label_time: number | null; behavior_evidence: BehaviorEvidence | null;
  graph_evidence: GraphEvidence | null; risk_assessment: RiskAssessment | null; plan: Plan | null;
  decision: Decision | null; analyst_label: number | null; model_version: string; prompt_version: string;
}
export interface ToolError { tool: string; error_type: string; message: string; retryable: boolean; }
export interface TraceEvent {
  trace_id: string; case_id: string; node: string;
  event_type: "llm_call" | "validation" | "guardrail_trip" | "fallback" | "interrupt" | "resume" | (string & {});
  agent: string | null; tool: string | null; payload_ref: string | null;
  tokens_in: number; tokens_out: number; latency_ms: number;
  timestamp?: string | number;   // src/contracts/trace.py not seen
}
export interface Faithfulness {
  R1: 0 | 1; R2: 0 | 1; R3: 0 | 1; R4: 0 | 1; R5: 0 | 1; score: number; failures: string[];
}

/* ---- API ---- */
export interface Health {
  status: "ok" | "degraded" | "down"; neo4j: "connected" | "degraded" | "offline"; neo4j_connected: boolean;
  llm_mode: LlmMode; provider: string | null; model: string | null; model_version: string; pending_reviews: number;
}
export interface ApiConfig { max_llm_calls: number; max_tokens: number; max_backtracks: number; max_plan_steps: number; }
export type DecideResponse = Decision & { review_id: string | null };
export interface CaseSummary {
  case_id: string; dataset: DatasetName; tag: DatasetTag; amount: number; event_time: number;
  action: ActionName | null; status: DecisionStatus | null; override_flag: boolean; human_required: boolean;
}
export interface CasePage { items: CaseSummary[]; next_cursor: string | null; total: number; }
export interface CaseQuery {
  tag?: DatasetTag; action?: ActionName; status?: DecisionStatus; overridden?: boolean;
  human_required?: boolean; q?: string; cursor?: string; limit?: number;
}
export interface GuardBand { inside: boolean; reason: string; upper_bound: number | null; }
export interface CaseDetail extends CaseRecord {
  case: Case; tag: DatasetTag; first_try_plan_valid: boolean; routing_path: string[]; llm_calls: number;
  total_tokens: number; backtrack_count: number; degraded: boolean; degraded_reason: string | null;
  faithfulness: Faithfulness | null; analyst_note: string | null; similar_cases: SimilarCasesCard | null;
  proposed_action: ActionName | null; guard_band: GuardBand; tool_errors: ToolError[];
}
export interface ApiGraphNode { id: string; type: string; label: string; hop: number; is_known_fraud: boolean; is_focus: boolean; }
export interface ApiGraphEdge {
  source: string; target: string; type: string;
  first_seen: number | null; step: number | null; amount: number | null;
}
export interface Neighborhood {
  nodes: ApiGraphNode[]; edges: ApiGraphEdge[]; truncated: boolean; returned: number; limit: number;
  illustrative: boolean;
}
export interface PendingReview {
  case_id: string; proposed_action: ActionName; justification: string; risk: RiskAssessment | null;
  degraded_reason: string | null; expected_exposure: number;
}
export interface Queue { items: PendingReview[]; count: number; }
export interface ResumeRequest {
  outcome: HumanOutcome; analyst_note?: string | null; final_action?: "APPROVE" | "CHALLENGE" | null;
}
export interface Skipped { status: "skipped" | "error"; reason: string; }
export interface IndexRow { id: string; type: string; file: string; generated_by: string; report_section: string; status: string; }
/** Report files are passed through verbatim; FE-3 narrows each one to the keys listed in UI_SPEC 4.5 / 4.6. */
export type ReportBlock = Record<string, unknown> | Skipped;
export type MetricsSummary = Record<
  | "m10_model_level" | "m10_system_level" | "m10_injection_suite" | "m10_segments" | "m10_llm_live_groq_ieee"
  | "a1" | "a2" | "a3" | "a4" | "a5" | "a6" | "a7" | "a8" | "m8_drift_preview" | "synthetic_drift_manifest",
  ReportBlock
> & { index_status: IndexRow[] | Skipped; request_counts: Record<string, number> };
