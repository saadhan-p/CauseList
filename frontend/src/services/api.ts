import axios from "axios";
import type {
  AdminAuthStatus,
  AdminLoginResponse,
  AuditLogEntry,
  BulkEnrichJobStatus,
  BulkReportItem,
  CauseListSearchResponse,
  ChannelAccessType,
  ChannelConfig,
  CollectionSource,
  CourtHallReportItem,
  DailySummaryResponse,
  DbMaintenanceResponse,
  DbStatsResponse,
  DbTableQueryResponse,
  DeleteDayResponse,
  EcourtsAutoSyncStatus,
  EcourtsCachedDate,
  EcourtsComplexInfo,
  EcourtsSyncBoardsResponse,
  FetchCauseListResponse,
  FetchJobStatusResponse,
  FrequentLawyerItem,
  LawyerReportItem,
  LivePushResponse,
  LivePushStatusResponse,
  ProcessMemoBatchRequest,
  PurgeDaysResponse,
  SearchFilters,
  TrafficAnalyticsResponse,
} from "../types/causelist";

const ADMIN_TOKEN_KEY = "causelist_admin_token";

export function getAdminToken(): string | null {
  try {
    return window.localStorage.getItem(ADMIN_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setAdminToken(token: string): void {
  try {
    window.localStorage.setItem(ADMIN_TOKEN_KEY, token);
  } catch {
    // ignore storage quota errors
  }
}

export function clearAdminToken(): void {
  try {
    window.localStorage.removeItem(ADMIN_TOKEN_KEY);
  } catch {
    // ignore
  }
}

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "",
});

api.interceptors.request.use((config) => {
  const token = getAdminToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const requestUrl = String(error?.config?.url || "");
    if (error?.response?.status === 401 && !requestUrl.includes("/api/admin/auth/login")) {
      clearAdminToken();
    }
    return Promise.reject(error);
  }
);

export async function getAdminAuthStatus(): Promise<AdminAuthStatus> {
  const { data } = await api.get("/api/admin/auth/status");
  return data;
}

export async function loginAdmin(
  username: string,
  password: string
): Promise<AdminLoginResponse> {
  const { data } = await api.post("/api/admin/auth/login", { username, password });
  setAdminToken(data.access_token);
  return data;
}

export async function logoutAdmin(): Promise<void> {
  const token = getAdminToken();
  clearAdminToken();
  if (!token) return;
  try {
    await api.post("/api/admin/auth/logout", null, {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    // Ignore errors when session is already expired or server unreachable
  }
}

export async function getAuditLogs(limit = 30): Promise<AuditLogEntry[]> {
  const { data } = await api.get("/api/admin/audit-logs", { params: { limit } });
  return data;
}

export async function generateProcessMemoPdfBlob(
  payload: ProcessMemoBatchRequest
): Promise<Blob> {
  const response = await api.post("/api/export/process-memo", payload, {
    responseType: "blob",
  });
  return new Blob([response.data], { type: "application/pdf" });
}

export async function previewProcessMemoPages(
  payload: ProcessMemoBatchRequest
): Promise<{ total_pages: number; rendered_pages: number; preview_pages: string[] }> {
  const { data } = await api.post("/api/export/process-memo/preview", payload);
  return data;
}

export async function exportProcessMemoPdf(
  payload: ProcessMemoBatchRequest,
  downloadFilename?: string
): Promise<void> {
  const blob = await generateProcessMemoPdfBlob(payload);
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  const fallbackName = `process_memo_${(payload.lawyer_name || "lawyer").replace(/\s+/g, "_")}_${payload.hearing_date || "memo"}.pdf`;
  link.setAttribute("download", downloadFilename || fallbackName);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export async function getHealth(): Promise<{
  status: string;
  telegram_configured: boolean;
  demo_mode_enabled: boolean;
}> {
  const { data } = await api.get("/health");
  return data;
}

export async function getChannels(): Promise<ChannelConfig[]> {
  const { data } = await api.get("/api/channels");
  return data;
}

export async function addChannel(payload: {
  name: string;
  username_or_link: string;
  district: string;
  court_name: string;
  access_type: ChannelAccessType;
}): Promise<ChannelConfig> {
  const { data } = await api.post("/api/channels", payload);
  return data;
}

export async function deleteChannel(channelId: string): Promise<void> {
  await api.delete(`/api/channels/${channelId}`);
}

export async function getDistricts(): Promise<string[]> {
  const { data } = await api.get("/api/districts");
  return data;
}

export async function fetchCauseList(
  hearingDate: string,
  channels?: string[],
  options?: {
    source?: CollectionSource;
    complexKey?: string;
    fullScan?: boolean;
    resume?: boolean;
  }
): Promise<FetchCauseListResponse> {
  const { data } = await api.post(
    "/api/causelist/fetch",
    {
      hearing_date: hearingDate,
      channels,
      use_demo_if_unconfigured: true,
      source: options?.source || "auto",
      complex_key: options?.complexKey || "all",
      full_scan: options?.fullScan || false,
      resume: options?.resume ?? true,
    },
    { timeout: 300000 }
  );
  return data;
}

export async function startFetchCauseList(
  hearingDate: string,
  channels?: string[],
  options?: {
    source?: CollectionSource;
    complexKey?: string;
    fullScan?: boolean;
    resume?: boolean;
  }
): Promise<FetchJobStatusResponse> {
  const { data } = await api.post("/api/causelist/fetch/start", {
    hearing_date: hearingDate,
    channels,
    use_demo_if_unconfigured: true,
    source: options?.source || "auto",
    complex_key: options?.complexKey || "all",
    full_scan: options?.fullScan || false,
    resume: options?.resume ?? true,
  });
  return data;
}

export async function getEcourtsComplexes(): Promise<EcourtsComplexInfo[]> {
  const { data } = await api.get("/api/ecourts/complexes");
  return data;
}

export async function getEcourtsCachedDates(): Promise<EcourtsCachedDate[]> {
  const { data } = await api.get("/api/ecourts/cached-dates");
  return data?.dates || [];
}

export async function importEcourtsCachedDate(
  hearingDate: string,
  complexKey = "all"
): Promise<FetchCauseListResponse> {
  const { data } = await api.post("/api/ecourts/import-cached", {
    hearing_date: hearingDate,
    complex_key: complexKey,
  });
  return data;
}

export async function getEcourtsSyncBoards(
  hearingDate: string,
  complexKey = "all"
): Promise<EcourtsSyncBoardsResponse> {
  const { data } = await api.get("/api/ecourts/sync-boards", {
    params: {
      date: hearingDate,
      complex_key: complexKey === "all" ? undefined : complexKey,
    },
  });
  return data;
}

export async function retryFailedEcourtsBoards(
  hearingDate: string,
  complexKey = "all"
): Promise<FetchJobStatusResponse> {
  const { data } = await api.post("/api/ecourts/retry-failed", {
    hearing_date: hearingDate,
    complex_key: complexKey,
  });
  return data;
}

export async function retrySingleEcourtsBoard(payload: {
  hearingDate: string;
  complexKey: string;
  estCode: string;
  courtNo: string;
  listType: string;
}): Promise<FetchJobStatusResponse> {
  const { data } = await api.post("/api/ecourts/retry-board", {
    hearing_date: payload.hearingDate,
    complex_key: payload.complexKey,
    est_code: payload.estCode,
    court_no: payload.courtNo,
    list_type: payload.listType,
  });
  return data;
}

export async function getEcourtsAutoSync(): Promise<EcourtsAutoSyncStatus> {
  const { data } = await api.get("/api/ecourts/auto-sync");
  return data;
}

export async function updateEcourtsAutoSync(payload: {
  enabled?: boolean;
  run_time_ist?: string;
  complex_key?: string;
  full_scan?: boolean;
  target_day?: "auto" | "today" | "tomorrow" | "custom";
  run_date?: string;
  target_date?: string;
  auto_retry_enabled?: boolean;
  retry_delay_minutes?: number;
}): Promise<EcourtsAutoSyncStatus> {
  const { data } = await api.put("/api/ecourts/auto-sync", payload);
  return data;
}

export async function runEcourtsAutoSyncNow(): Promise<{
  job: Record<string, any>;
  config: EcourtsAutoSyncStatus;
}> {
  const { data } = await api.post("/api/ecourts/auto-sync/run-now");
  return data;
}

export async function downloadBulkExcelTemplate(): Promise<void> {
  const response = await api.get("/api/cases/bulk-template", { responseType: "blob" });
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", "court_bulk_template.xlsx");
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export async function startBulkEnrichAsync(
  file: File,
  complexKey = "auto",
  maxCacheAgeHours = 24
): Promise<{ job_id: string; status: string; status_url: string; download_url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("complex_key", complexKey);
  formData.append("max_cache_age_hours", String(maxCacheAgeHours));
  const { data } = await api.post("/api/cases/bulk-enrich/async", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function getBulkEnrichJobStatus(jobId: string): Promise<BulkEnrichJobStatus> {
  const { data } = await api.get(`/api/cases/bulk-enrich/${encodeURIComponent(jobId)}`);
  return data;
}

export async function getBulkReports(): Promise<BulkReportItem[]> {
  const { data } = await api.get("/api/cases/bulk-reports");
  return data?.reports || [];
}

export async function downloadEnrichedExcel(jobId: string): Promise<void> {
  const response = await api.get(`/api/cases/bulk-enrich/${encodeURIComponent(jobId)}/download`, {
    responseType: "blob",
  });
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `court_report_${jobId}.xlsx`);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export async function getFetchCauseListStatus(
  jobId: string
): Promise<FetchJobStatusResponse> {
  const { data } = await api.get(`/api/causelist/fetch/status/${encodeURIComponent(jobId)}`);
  return data;
}

export async function uploadCauseListFile(
  hearingDate: string,
  file: File,
  district = "",
  courtName = ""
): Promise<FetchCauseListResponse> {
  const formData = new FormData();
  formData.append("hearing_date", hearingDate);
  formData.append("district", district);
  formData.append("court_name", courtName);
  formData.append("file", file);
  const { data } = await api.post("/api/causelist/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function getStoredDates(): Promise<string[]> {
  const { data } = await api.get("/api/causelist/dates");
  return data;
}

export async function getStoredCollection(
  hearingDate: string
): Promise<FetchCauseListResponse | null> {
  const { data } = await api.get("/api/causelist/collection", {
    params: { hearing_date: hearingDate },
  });
  return data;
}

export async function searchCauseList(filters: SearchFilters): Promise<CauseListSearchResponse> {
  const { data } = await api.get("/api/causelist/search", { params: filters });
  return data;
}

export async function getDailySummary(hearingDate: string): Promise<DailySummaryResponse> {
  const { data } = await api.get("/api/causelist/summary", {
    params: { hearing_date: hearingDate },
  });
  return data;
}

export async function getLawyerReport(
  hearingDate: string,
  district?: string,
  lawyerName?: string
): Promise<LawyerReportItem[]> {
  const { data } = await api.get("/api/reports/lawyers", {
    params: { hearing_date: hearingDate, district, lawyer_name: lawyerName },
  });
  return data;
}

export async function getFrequentLawyers(
  hearingDate: string,
  limit = 8
): Promise<FrequentLawyerItem[]> {
  const { data } = await api.get("/api/reports/frequent-lawyers", {
    params: { hearing_date: hearingDate, limit },
  });
  return data;
}

export async function getCourtHallReport(
  hearingDate: string,
  district?: string,
  courtHall?: string
): Promise<CourtHallReportItem[]> {
  const { data } = await api.get("/api/reports/court-halls", {
    params: { hearing_date: hearingDate, district, court_hall: courtHall },
  });
  return data;
}

export async function exportFile(format: "pdf" | "excel", filters: SearchFilters): Promise<void> {
  const response = await api.post(`/api/export/${format}`, filters, {
    responseType: "blob",
  });
  const ext = format === "pdf" ? "pdf" : "xlsx";
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `causelist_${filters.hearing_date}.${ext}`);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export async function getDbStats(): Promise<DbStatsResponse> {
  const { data } = await api.get("/api/admin/db/stats");
  return data;
}

export async function queryDbTable(params: {
  table_name: string;
  page?: number;
  page_size?: number;
  search?: string;
  hearing_date?: string;
  needs_verification?: boolean;
}): Promise<DbTableQueryResponse> {
  const { data } = await api.get("/api/admin/db/table", { params });
  return data;
}

export async function compactDatabase(): Promise<DbMaintenanceResponse> {
  const { data } = await api.post("/api/admin/db/compact");
  return data;
}

export async function deleteDay(hearingDate: string): Promise<DeleteDayResponse> {
  const { data } = await api.delete(`/api/admin/days/${encodeURIComponent(hearingDate)}`);
  return data;
}

export async function purgeOldDays(keepDays = 3): Promise<PurgeDaysResponse> {
  const { data } = await api.post("/api/admin/days/purge", null, {
    params: { keep_days: keepDays },
  });
  return data;
}

export async function trackPageVisit(path: string, referrer?: string): Promise<void> {
  await api.post("/api/analytics/visit", { path, referrer: referrer || undefined });
}

export async function getTrafficAnalytics(days = 14): Promise<TrafficAnalyticsResponse> {
  const { data } = await api.get("/api/admin/analytics/traffic", { params: { days } });
  return data;
}

export interface MakeListFetchItem {
  id: number;
  lawyer_names: string;
  device_type: string;
  date_ist: string;
  created_at: string;
}

export async function trackMakeListFetch(lawyerNames: string[]): Promise<void> {
  if (!lawyerNames.length) return;
  await api.post("/api/analytics/makelist-fetch", { lawyer_names: lawyerNames });
}

export async function getMakeListFetches(
  days = 7
): Promise<{ days: number; total: number; items: MakeListFetchItem[] }> {
  const { data } = await api.get("/api/admin/analytics/makelist-fetches", { params: { days } });
  return data;
}

export async function getLivePushStatus(): Promise<LivePushStatusResponse> {
  const { data } = await api.get("/api/admin/live-push/status");
  return data;
}

export async function pushDateToLive(
  hearingDate: string,
  keepDays = 4
): Promise<LivePushResponse> {
  const { data } = await api.post("/api/admin/live-push", {
    hearing_date: hearingDate,
    keep_days: keepDays,
  });
  return data;
}
