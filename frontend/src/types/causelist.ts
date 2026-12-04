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

export interface DbTableQueryResponse {
  table_name: string;
  total: number;
  limit: number;
  offset: number;
  columns: string[];
  rows: Record<string, any>[];
}


