import axios from "axios";
import type {
  AdminAuthStatus,
  AdminLoginResponse,
  AuditLogEntry,
  CauseListRecord,
  ChannelAccessType,
  ChannelConfig,
  CourtHallReportItem,
  DailySummaryResponse,
  DbMaintenanceResponse,
  DbStatsResponse,
  DbTableQueryResponse,
  DeleteDayResponse,
  FetchCauseListResponse,
  FetchJobStatusResponse,
  LawyerReportItem,
  ProcessMemoBatchRequest,
  PurgeDaysResponse,
  SearchFilters,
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
  channels?: string[]
): Promise<FetchCauseListResponse> {
  const { data } = await api.post(
    "/api/causelist/fetch",
    {
      hearing_date: hearingDate,
      channels,
      use_demo_if_unconfigured: true,
    },
    { timeout: 300000 }
  );
  return data;
}

export async function startFetchCauseList(
  hearingDate: string,
  channels?: string[]
): Promise<FetchJobStatusResponse> {
  const { data } = await api.post("/api/causelist/fetch/start", {
    hearing_date: hearingDate,
    channels,
    use_demo_if_unconfigured: true,
  });
  return data;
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

export async function searchCauseList(filters: SearchFilters): Promise<CauseListRecord[]> {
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


