export type InquiryCode = 'US' | 'UK';

export type RelationType =
  | 'direct_contradiction'
  | 'temporal_shift'
  | 'corroboration'
  | 'discrepancy'
  | string;

export interface FindingsMeta {
  project: string;
  mode: string;
  corpus_tokens_measured: number;
  pages_count: number;
  witnesses_count: number;
  cold_latency_s: number;
  warm_latency_s: number;
  warm_cost_usd: number;
  cache_hit_pct: number;
  verified_contradictions_count: number;
  outside_128k_count: number;
}

export interface WitnessSegment {
  id: string;
  name: string;
  role: string;
  inquiry: InquiryCode;
  page_start: number;
  page_end: number;
  token_start: number;
  token_end: number;
}

export interface TestimonyClaim {
  witness_id: string;
  witness_name: string;
  witness_role?: string;
  inquiry: InquiryCode;
  page: string;
  quote: string;
  token_offset: number;
  source_url: string;
  scan_url: string;
}

export interface OfficialReportRef {
  quote: string;
  page: string;
  url: string;
  post_hoc_note?: string;
}

export interface SnapTriage {
  same_event: number;
  temporal_shift: number;
  verdict: RelationType;
}

export interface Contradiction {
  id: string;
  topic: string;
  headline: string;
  relation_type: RelationType;
  verified_verbatim: boolean;
  token_distance: number;
  outside_128k: boolean;
  missed_by_short_arms: boolean;
  claim_a: TestimonyClaim;
  claim_b: TestimonyClaim;
  official_report?: OfficialReportRef;
  snap_triage?: SnapTriage;
  corroborating_witnesses?: string[];
}

export type LifeboatPhase = 'launch' | 'transfer' | 'rescue';

export interface LifeboatCountReport {
  witness: string;
  inquiry: InquiryCode;
  page: string;
  count_label: string;
  phase: LifeboatPhase | string;
  quote?: string;
}

export interface LifeboatData {
  id: string;
  label: string;
  side: 'starboard' | 'port';
  x_pct: number;
  y_pct: number;
  capacity?: number;
  launched_time?: string;
  reported_counts: LifeboatCountReport[];
  official_report_count: string;
  status: 'direct_contradiction' | 'temporal_shift' | 'consistent' | string;
  transfers_to: string[];
  contradiction_ids: string[];
  summary_note?: string;
}

export interface BenchmarkArm {
  id: string;
  label: string;
  window_label: string;
  recall_pct: number;
  precision_pct: number;
  verbatim_pct?: number;
  verified_clashes: number;
  calls: number;
  median_s: number;
  cost_usd: number;
}

export interface BenchmarkData {
  task: string;
  same_model: string;
  display_mode?: string;
  tradeoff_note?: string;
  methodology_note?: string;
  arms: BenchmarkArm[];
}

export interface FindingsDataset {
  meta: FindingsMeta;
  witnesses: WitnessSegment[];
  contradictions: Contradiction[];
  lifeboats: LifeboatData[];
  benchmark: BenchmarkData;
}

export type ActiveTab = 'ribbon' | 'lifeboats' | 'benchmark';
export type TopicFilter = 'all' | 'breakup' | 'boat-c' | 'transfers' | string;
