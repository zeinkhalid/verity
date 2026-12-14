export type VerdictLabel =
  | "SUPPORTED"
  | "SCOPE_DRIFT"
  | "DISPUTED"
  | "CONTRADICTED"
  | "UNSUPPORTED";

export type DecisionSource = "deterministic" | "nli" | "nli_plus_escalation";
export type RetrievalChannel = "support" | "counter";
export type RunMode = "qa" | "draft_audit" | "reviewer";

export interface NoteRecord {
  note_id: string;
  workspace_id: string;
  title: string;
  content: string;
  claim_id?: string | null;
  doc_id?: string | null;
  quote?: string | null;
  created_at: string;
}

export interface WorkspaceRecord {
  workspace_id: string;
  name: string;
  description: string;
  created_at: string;
}

export interface DocumentRecord {
  doc_id: string;
  workspace_id: string;
  title: string;
  source_type: "md" | "txt" | "pdf";
  canonical_text: string;
  sha256: string;
  created_at: string;
}

export interface AtomicClaim {
  claim_id: string;
  original_sentence_idx: number;
  text: string;
  qualifiers: string[];
  claim_type: "factual" | "numeric" | "causal" | "normative";
}

export interface NLIScores {
  entailment: number;
  neutral: number;
  contradiction: number;
}

export interface DeterministicFlags {
  offset_verified: boolean;
  numeric_mismatch: boolean;
  unit_mismatch: boolean;
  negation_clash: boolean;
  qualifier_dropped: boolean;
  notes: string[];
}

export interface EvidenceLink {
  span_id: string;
  doc_id: string;
  doc_title: string;
  start_char: number;
  end_char: number;
  verbatim_quote: string;
  retrieval_channel: RetrievalChannel;
  nli_scores: NLIScores | null;
  deterministic_flags: DeterministicFlags;
}

export interface ClaimVerdict {
  claim: AtomicClaim;
  verdict: VerdictLabel;
  confidence: number;
  decision_source: DecisionSource;
  supporting_spans: EvidenceLink[];
  contradicting_spans: EvidenceLink[];
  explanation: string;
}

export interface AuditRunArtifact {
  run_id: string;
  mode: RunMode;
  workspace_id: string;
  input_text: string;
  synthesized_answer?: string | null;
  claims: ClaimVerdict[];
  abstention_triggered: boolean;
  summary_metrics: Record<string, number | string>;
  created_at: string;
}

export interface ReplayBundle {
  pack_id: string;
  workspace: WorkspaceRecord;
  documents: DocumentRecord[];
  sample_qa_question: string;
  sample_flawed_ai_draft: string;
  draft_audit_run: AuditRunArtifact;
  qa_run: AuditRunArtifact;
  reviewer_run?: AuditRunArtifact;
}

export interface DemoPackMeta {
  pack_id: string;
  name: string;
  domain: string;
  description: string;
}

export interface EvalPerClassMetric {
  precision: number;
  recall: number;
  f1: number;
  support: number;
}

export interface EvalFailureCase {
  id: string;
  pack_id: string;
  category: string;
  claim: string;
  expected: VerdictLabel;
  predicted: VerdictLabel;
  explanation: string;
}

export interface EvalVariantMetrics {
  total_cases: number;
  accuracy: number;
  macro_f1: number;
  conflict_recall: number;
  scope_drift_recall: number;
  hallucination_leak_rate: number;
  offset_provenance_rate: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  per_class: Record<VerdictLabel, EvalPerClassMetric>;
  failure_count: number;
  failure_cases: EvalFailureCase[];
}

export interface EvalVariantResult {
  variant_id: string;
  name: string;
  description: string;
  metrics: EvalVariantMetrics;
}

export interface EvalReport {
  generated_at: string;
  dataset_name: string;
  dataset_version: string;
  total_cases: number;
  embedding_model: string;
  nli_model: string;
  variants: EvalVariantResult[];
}
