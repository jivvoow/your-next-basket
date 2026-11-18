// Types for the synthetic serving artifacts (docs/data-contract.md, src/ynb/serving/schema.py).
// Only the fields the UI reads are typed; the loader verifies the whole files first.

export type RepeatModel = 'M1' | 'M3_B' | 'M0';
export type ModelKey = RepeatModel | 'M2_cosine';
export type Provenance = 'LIVE' | 'PRECOMPUTED' | 'BROWSER';
export type Source = 'personal' | 'item_cf' | 'popularity' | 'popularity_fallback';
export type Segment = 'loyal' | 'explorer' | 'short' | 'long';

export interface Product {
  product_id: number;
  name: string;
  aisle_id: number;
  aisle: string;
  department_id: number;
  department: string;
  icon: string;
  popularity_rank: number;
}

export interface Contribution {
  feature: string;
  value: number;
}

export interface ReasonDetail {
  // M1
  freq?: number;
  n_orders?: number;
  orders_since_last?: number;
  lambda?: number;
  // M3-B
  top_contributions?: Contribution[];
  method?: string;
  /** TreeSHAP bias and the sum of ALL feature contributions: base_value + contrib_sum = score (4-7) */
  base_value?: number;
  contrib_sum?: number;
  // M0
  pop_rank?: number;
  pop_count?: number;
  // M2
  because_of?: number;
  because_share?: number;
}

export interface RecItem {
  rank: number;
  product_id: number;
  score: number;
  source: Source;
  provenance: Provenance;
  model_version: string;
  reason: string;
  reason_detail: ReasonDetail;
}

export interface CustomerRecs {
  repeat: Record<RepeatModel, RecItem[]>;
  discovery: { M2_cosine: RecItem[] };
}

export interface Customer {
  demo_id: string;
  segment: Segment;
  n_past_orders: number;
  median_interval_days: number;
  mean_basket_size: number;
  repeat_share_history: number;
  top_categories: { department_id: number; share: number }[];
  frequent_items: { product_id: number; count: number }[];
  recent_orders: { order_number: number; days_since_prior: number | null; items: number[] }[];
  next_basket: { product_id: number; is_repeat: boolean }[];
}

export interface ManifestModel {
  model_version: string;
  params: Record<string, unknown>;
  trained_on: string;
}

export interface Manifest {
  schema_version: number;
  dataset: string;
  dataset_version: string;
  created_at: string;
  git_commit: string | null;
  inputs: Record<string, string>;
  models: Record<string, ManifestModel>;
  files: Record<string, { sha256: string; bytes: number }>;
}

export interface CI {
  mean: number;
  lo: number;
  hi: number;
  n_users: number;
}

export type MetricKey = 'ndcg@10' | 'recall@10' | 'recall_repeat@10' | 'recall_new@10';

export interface ModelMetrics {
  overall: Record<MetricKey, CI>;
  catalog_coverage: number;
  share_top1pct_popular: number;
  model_key: ModelKey;
  model_version: string;
}

export interface Metrics {
  population: string;
  notes: string[];
  /** keys as exported: M0, M1, M3_B, M2_cosine_discovery */
  models: Record<string, ModelMetrics>;
  /** e.g. "M3_B - M1" -> per-metric paired bootstrap difference */
  paired: Record<string, Partial<Record<MetricKey, CI>>>;
}

/** Everything the app may render — produced only by `loadVerifiedData`. */
export interface AppData {
  manifest: Manifest;
  products: Map<number, Product>;
  categories: Map<number, string>;
  customers: Customer[];
  customerNote: string;
  scoreNote: string;
  metricsNotes: string[];
  metrics: Metrics;
  recs: Record<string, CustomerRecs>;
  /** playground (BROWSER) cosine neighbor table: product -> [[neighbor, sim], …] (neighbors.json) */
  neighbors: Map<number, [number, number][]>;
  /** popularity ranking (M0 order) used to fill short playground lists */
  popularity: number[];
  /** records whose reason failed the browser consistency check -> reason is not shown (4-7) */
  reasonIssues: Map<RecItem, string[]>;
}
