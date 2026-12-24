export type Status =
  | "ok" | "delayed" | "historical" | "stale" | "partial" | "unavailable" | "error" | "not_configured";
export type Timeliness = "realtime" | "delayed" | "unspecified" | "eod" | "historical" | "reference";

export interface Provenance {
  source: string;
  source_id: string;
  source_url?: string | null;
  fetched_at: string;
  as_of?: string | null;
  timeliness: Timeliness;
  delay_minutes?: number | null;
  frequency?: string | null;
  unit?: string | null;
  currency?: string | null;
  status: Status;
  note?: string | null;
  cached: boolean;
}

export interface Envelope<T> {
  data: T;
  provenance: Provenance;
  errors: string[];
}

export interface Bar { t: number; o: number | null; h: number | null; l: number | null; c: number; v: number | null; a?: number | null }

export interface MonitorRow {
  symbol: string;
  name: string;
  price: number | null;
  change: number | null;
  change_pct: number | null;
  perf: Record<string, number | null>;
  change_bp?: number | null; // yields only
  perf_bp?: Record<string, number | null>; // yields only
  spark: number[];
  currency?: string;
  market_time?: number;
  market_state?: string;
  delay_minutes?: number | null;
  realtime?: boolean;
  price_source?: string | null;
  exchange?: string;
  high_52w?: number;
  low_52w?: number;
  vol_1y?: number | null;
  [k: string]: unknown;
}

export interface Point { date: string; value: number }
