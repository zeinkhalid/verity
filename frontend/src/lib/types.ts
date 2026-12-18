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

export interface QuizQuestion {
  question_id: string;
  question: string;
  options: string[];
  correct_index: number;
  explanation: string;
  source_doc_id: string;
  source_doc_title: string;
  start_char: number;
  end_char: number;
  source_quote: string;
}

export interface QuizSet {
  quiz_id: string;
  workspace_id: string;
  topic?: string | null;
  questions: QuizQuestion[];
  created_at: string;
}

export type SpacedRating = "again" | "hard" | "good" | "easy";
export type FlashcardCoverage = "standard" | "full";

export interface FlashcardRecord {
  card_id: string;
  workspace_id: string;
  front: string;
  back: string;
  mastered: boolean;
  repetitions?: number;
  interval_days?: number;
  ease_factor?: number;
  next_review_at?: string | null;
  source_doc_id: string;
  source_doc_title: string;
  start_char: number;
  end_char: number;
  source_quote: string;
  created_at: string;
}

export interface ConceptCitation {
  doc_id: string;
  doc_title: string;
  start_char: number;
  end_char: number;
  source_quote: string;
}

export interface StudyGuideLesson {
  lesson_id: string;
  lesson_number: number;
  title: string;
  core_idea: string;
  eli5_explanation: string;
  deep_explanation: string;
  step_by_step: string[];
  real_world_example: string;
  memory_hook: string;
  watch_out?: string | null;
  citations: ConceptCitation[];
}

export interface StudyGuideResponse {
  workspace_id: string;
  topic?: string | null;
  overview: string;
  lessons: StudyGuideLesson[];
  used_llm: boolean;
}

export interface ConceptExplainResponse {
  concept: string;
  one_liner: string;
  eli5_analogy: string;
  step_by_step: string[];
  deep_dive: string;
  exam_precision: string;
  memory_hook: string;
  common_misconception: string;
  citations: ConceptCitation[];
  used_llm: boolean;
}

export interface FeynmanPoint {
  point: string;
  correction?: string | null;
  source_doc_id?: string | null;
  source_doc_title?: string | null;
  start_char?: number | null;
  end_char?: number | null;
  source_quote?: string | null;
}

export interface FeynmanGradeResponse {
  topic: string;
  score: number;
  readiness_label: string;
  verdict_summary: string;
  nailed_points: FeynmanPoint[];
  missed_points: FeynmanPoint[];
  inaccuracies: FeynmanPoint[];
  model_answer: string;
  used_llm: boolean;
}

export interface SourceFocusSpan {
  doc_id: string;
  doc_title: string;
  start_char: number;
  end_char: number;
  quote: string;
  tone?: "blue" | "green" | "orange" | "red";
}

export interface WritingStyleFlag {
  start_char: number;
  end_char: number;
  flagged_text: string;
  category: string;
  suggestion: string;
}

export interface WritingMetrics {
  word_count: number;
  sentence_count: number;
  avg_sentence_length: number;
  burstiness_score: number;
  lexical_diversity: number;
  cliche_count: number;
  passive_voice_pct: number;
}

export interface WritingAnalysisResponse {
  naturalness_score: number;
  style_label: string;
  disclaimer: string;
  metrics: WritingMetrics;
  flags: WritingStyleFlag[];
  tips: string[];
}

export interface WritingPolishResponse {
  tone: string;
  original_text: string;
  polished_text: string;
  used_llm: boolean;
  before_analysis: WritingAnalysisResponse;
  after_analysis: WritingAnalysisResponse;
}

export interface WorkspaceRecord {
  workspace_id: string;
  owner_id?: string | null;
  name: string;
  description: string;
  created_at: string;
}

export interface UserPublic {
  user_id: string;
  name: string;
  email: string;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserPublic;
}

export type SourceType =
  | "md"
  | "txt"
  | "pdf"
  | "pptx"
  | "docx"
  | "csv"
  | "audio"
  | "video"
  | "image"
  | "youtube"
  | "web";

export interface DocumentRecord {
  doc_id: string;
  workspace_id: string;
  title: string;
  source_type: SourceType;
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
