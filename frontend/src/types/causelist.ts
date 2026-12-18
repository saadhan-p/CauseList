export type ChannelAccessType = "public" | "private";
export type ChannelCollectionStatus = "success" | "empty" | "failed" | "unconfigured";

export interface ChannelConfig {
  id: string;
  name: string;
  username_or_link: string;
  district: string;
  court_name: string;
  access_type: ChannelAccessType;
  enabled: boolean;
}

export interface SourceReference {
  telegram_channel: string;
  source_message_id: string;
  file_name?: string | null;
}

export interface CauseListRecord {
  hearing_date: string;
  district: string;
  court_name: string;
  court_hall: string;
  judge_name: string;
  case_number: string;
  petitioner: string;
  respondent: string;
  lawyer_name: string;
  case_stage: string;
  telegram_channel: string;
  source_message_id: string;
  source_references: SourceReference[];
  needs_verification: boolean;
  verification_reason: string;
}

export interface ChannelResult {
  channel_id: string;
  channel_name: string;
  district: string;
  status: ChannelCollectionStatus;
  messages_scanned: number;
  documents_downloaded: number;
  records_extracted: number;
  error?: string | null;
}

export interface FetchCauseListResponse {
  hearing_date: string;
  is_complete: boolean;
  is_demo_data: boolean;
  total_channels_checked: number;
  successful_channels: number;
  empty_channels: number;
  failed_channels: number;
  documents_downloaded: number;
  records_extracted: number;
  records_requiring_verification: number;
  channel_results: ChannelResult[];
  records: CauseListRecord[];
  warnings: string[];
}

export interface DailySummaryResponse {
  hearing_date: string;
  is_complete: boolean;
  is_demo_data: boolean;
  total_channels_checked: number;
  successful_channels: number;
  empty_channels: number;
  failed_channels: number;
  documents_downloaded: number;
  total_records: number;
  records_requiring_verification: number;
  unique_lawyers: number;
  unique_court_halls: number;
  unique_districts: number;
  channel_results: ChannelResult[];
  warnings: string[];
}

export interface LawyerReportItem {
  lawyer_name: string;
  total_cases: number;
  districts: string[];
  court_halls: string[];
  cases: CauseListRecord[];
}

export interface FrequentLawyerItem {
  lawyer_name: string;
  total_cases: number;
}

export interface CourtHallReportItem {
  court_hall: string;
  court_name: string;
  district: string;
  judge_name: string;
  total_cases: number;
  lawyers: string[];
  cases: CauseListRecord[];
}

export interface SearchFilters {
  hearing_date: string;
  lawyer_name?: string;
  court_hall?: string;
  district?: string;
  court_name?: string;
  query?: string;
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_order?: "asc" | "desc";
}

export interface CauseListSearchResponse {
  items: CauseListRecord[];
  total: number;
  page: number;
  page_size: number;
}

export interface DbTableInfo {
  name: string;
  row_count: number;
  columns: string[];
}

export interface DbDateBreakdown {
  hearing_date: string;
  record_count: number;
}

export interface DbStatsResponse {
  dialect: string;
  db_path: string;
  db_filename: string;
  file_size_bytes: number;
  file_size_formatted: string;
  database_total_bytes?: number;
  database_total_formatted?: string;
  freelist_pages: number;
  total_records: number;
  total_collections: number;
  tables: DbTableInfo[];
  dates: DbDateBreakdown[];
}

export interface DbMaintenanceResponse {
  dialect: string;
  before_bytes: number;
  after_bytes: number;
  reclaimed_bytes: number;
}

export interface DeleteDayResponse {
  hearing_date: string;
  deleted_records: number;
  deleted_ecourts_records?: number;
  deleted_sync_boards?: number;
  deleted_snapshots?: number;
  deleted_collection: boolean;
}

export interface PurgeDaysResponse {
  keep_days: number;
  cutoff_date: string;
  deleted_dates: string[];
  deleted_records: number;
}

export interface FetchJobStatusResponse {
  job_id: string;
  hearing_date: string;
  status: "queued" | "running" | "completed" | "failed";
  percent: number;
  stage: string;
  detail: string;
  completed_items: number;
  total_items: number;
  records_found: number;
  result?: FetchCauseListResponse | null;
  error?: string | null;
}

export interface AdminAuthStatus {
  auth_required: boolean;
  authenticated: boolean;
  locked?: boolean;
  retry_after_seconds?: number;
  remaining_attempts?: number;
  max_attempts?: number;
}

export interface AdminLoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface AuditLogEntry {
  id: number;
  event_type: string;
  hearing_date: string | null;
  summary: string;
  details: Record<string, any>;
  created_at: string | null;
}

export interface ProcessMemoItem {
  court_hall_number: string;
  case_prefix: string;
  case_number_part: string;
  case_year: string;
  petitioner: string;
  respondent: string;
  process_type: "SUMMONS" | "NBW";
  process_fee: "₹2" | "₹3";
  party_witness: string;
  memo_date: string;
}

export interface ProcessMemoBatchRequest {
  lawyer_name: string;
  hearing_date: string;
  items: ProcessMemoItem[];
}

export type CollectionSource = "auto" | "ecourts" | "telegram" | "both";

export interface EcourtsComplexInfo {
  key: string;
  name: string;
  short_name: string;
  complex_code: string;
  entry_count: number;
  judge_count: number;
}

export interface EcourtsCachedDate {
  date: string;
  ecourts_date: string;
  count: number;
}

export interface EcourtsComplexBoardStats {
  key: string;
  short_name: string;
  total: number;
  done: number;
  pending: number;
  failed: number;
  rows_synced: number;
}

export interface EcourtsSyncBoardsResponse {
  causelist_date: string;
  total: number;
  done: number;
  pending: number;
  failed: number;
  rows_synced: number;
  by_complex: EcourtsComplexBoardStats[];
  failed_boards: {
    complex_key: string;
    est_code: string;
    court_no: string;
    court_name?: string | null;
    list_type: string;
    error?: string | null;
    updated_at?: string | null;
  }[];
}

export interface EcourtsAutoSyncActiveJob {
  job_id: string;
  status: string;
  target_date: string;
  complex_key: string;
  completed_complexes: number;
  total_complexes: number;
  current_complex?: string | null;
  completed_boards: number;
  total_boards: number;
  current_board?: string | null;
  rows_synced: number;
  elapsed_seconds?: number;
  eta_seconds?: number | null;
}

export interface EcourtsAutoSyncStatus {
  enabled: boolean;
  run_time_ist: string;
  complex_key: string;
  full_scan: boolean;
  target_day: "auto" | "today" | "tomorrow" | "custom";
  run_date?: string | null;
  target_date?: string | null;
  auto_retry_enabled?: boolean;
  retry_delay_minutes?: number;
  pending_retry_at?: string | null;
  pending_retry_target_date?: string | null;
  last_retry_status?: string | null;
  last_retry_at?: string | null;
  last_run_date_ist?: string | null;
  last_job_id?: string | null;
  last_status?: string | null;
  last_rows_synced?: number | null;
  last_run_at?: string | null;
  next_run_at?: string | null;
  next_target_date?: string | null;
  active_job?: EcourtsAutoSyncActiveJob | null;
}

export interface BulkEnrichRow {
  case_number?: string | null;
  case_type?: string | null;
  registration_year?: string | null;
  cnr_number?: string | null;
  court_name?: string | null;
  petitioner_name?: string | null;
  respondent_name?: string | null;
  advocate_names?: string | null;
  previous_hearing_date?: string | null;
  next_hearing_date?: string | null;
  current_case_stage?: string | null;
  case_status?: string | null;
  retrieval_status?: string | null;
  retrieval_error?: string | null;
}

export interface BulkEnrichJobStatus {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  processed: number;
  total: number;
  retrieved_count: number;
  cache_hits: number;
  current_case?: string | null;
  current_step?: string | null;
  elapsed_seconds?: number | null;
  eta_seconds?: number | null;
  download_url?: string | null;
  total_rows?: number;
  rows?: BulkEnrichRow[];
  error?: string | null;
}

export interface BulkReportItem {
  job_id: string;
  filename: string;
  download_url: string;
  size_bytes: number;
  created_at: string;
}

export interface DbTableQueryResponse {
  table_name: string;
  total: number;
  limit: number;
  offset: number;
  columns: string[];
  rows: Record<string, any>[];
}

export interface TrafficDailyPoint {
  date: string;
  views: number;
  unique_visitors: number;
}

export interface TrafficTopPageItem {
  path: string;
  label: string;
  views: number;
  unique_visitors: number;
}

export interface TrafficDeviceItem {
  device: string;
  views: number;
  share_percent: number;
}

export interface TrafficReferrerItem {
  referrer: string;
  views: number;
}

export interface TrafficAnalyticsResponse {
  days: number;
  today_ist: string;
  today_views: number;
  today_unique_visitors: number;
  week_views: number;
  week_unique_visitors: number;
  period_views: number;
  period_unique_visitors: number;
  all_time_views: number;
  all_time_unique_visitors: number;
  daily_series: TrafficDailyPoint[];
  top_pages: TrafficTopPageItem[];
  device_breakdown: TrafficDeviceItem[];
  top_referrers: TrafficReferrerItem[];
}

export interface LivePushStatusResponse {
  configured: boolean;
  is_production: boolean;
}

export interface LivePushResponse {
  pushed: { hearing_date: string; records: number }[];
  skipped: string[];
  pruned_dates: string[];
  live_dates_remaining: { hearing_date: string; count: number }[];
}
