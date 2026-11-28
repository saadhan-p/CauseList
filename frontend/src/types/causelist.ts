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
  db_path: string;
  db_filename: string;
  file_size_bytes: number;
  file_size_formatted: string;
  total_records: number;
  total_collections: number;
  tables: DbTableInfo[];
  dates: DbDateBreakdown[];
}

export interface DbTableQueryResponse {
  table_name: string;
  total: number;
  limit: number;
  offset: number;
  columns: string[];
  rows: Record<string, any>[];
}


