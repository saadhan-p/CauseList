import { useEffect, useRef, useState } from "react";
import {
  Button,
  DatePicker,
  Form,
  Input,
  Modal,
  Popconfirm,
  Progress,
  Select,
  Table,
  Upload,
  message,
} from "antd";
import dayjs from "dayjs";
import {
  Activity,
  AlertTriangle,
  Calendar,
  Check,
  CheckCircle2,
  CloudUpload,
  Database,
  ExternalLink,
  Globe,
  ListFilter,
  Loader2,
  LogOut,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Table as TableIcon,
  Trash2,
  Upload as UploadIcon,
  Wrench,
  XCircle,
} from "lucide-react";
import { useLocation, useSearchParams } from "react-router-dom";
import { ChannelStatusBanner } from "../components/ChannelStatusBanner";
import { DbVerificationViewer } from "../components/DbVerificationViewer";
import { EasyCourtsLogo } from "../components/EasyCourtsLogo";
import { EcourtsSyncPanel } from "../components/EcourtsSyncPanel";
import { ErrorsDiagnosticsViewer } from "../components/ErrorsDiagnosticsViewer";
import { TrafficAnalyticsViewer } from "../components/TrafficAnalyticsViewer";
import {
  buildCollectionDiagnostics,
  diagnoseMessage,
} from "../utils/collectionDiagnostics";
import {
  addChannel,
  deleteChannel,
  deleteDay,
  getAdminAuthStatus,
  getChannels,
  getDistricts,
  getEcourtsCachedDates,
  getEcourtsComplexes,
  getEcourtsSyncBoards,
  getFetchCauseListStatus,
  getLivePushStatus,
  getStoredCollection,
  getStoredDates,
  importEcourtsCachedDate,
  loginAdmin,
  logoutAdmin,
  pushDateToLive,
  purgeOldDays,
  retryFailedEcourtsBoards,
  retrySingleEcourtsBoard,
  startFetchCauseList,
  uploadCauseListFile,
} from "../services/api";
import type {
  ChannelAccessType,
  ChannelConfig,
  ChannelResult,
  CollectionSource,
  EcourtsCachedDate,
  EcourtsComplexInfo,
  FetchCauseListResponse,
  FetchJobStatusResponse,
  LivePushStatusResponse,
} from "../types/causelist";

interface DashboardProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
  latestFetch: FetchCauseListResponse | null;
  onFetchComplete: (res: FetchCauseListResponse | null) => void;
}

export function Dashboard({
  selectedDate,
  onDateChange,
  latestFetch,
  onFetchComplete,
}: DashboardProps) {
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const [loading, setLoading] = useState(false);
  const [channels, setChannels] = useState<ChannelConfig[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [storedDates, setStoredDates] = useState<string[]>([]);
  const [ecourtsComplexes, setEcourtsComplexes] = useState<EcourtsComplexInfo[]>([]);
  const [ecourtsCachedDates, setEcourtsCachedDates] = useState<EcourtsCachedDate[]>([]);
  const [collectionSource, setCollectionSource] = useState<CollectionSource>("auto");
  const [complexKey, setComplexKey] = useState<string>("all");
  const [fullScan, setFullScan] = useState<boolean>(false);
  const [resumeCheckpoints, setResumeCheckpoints] = useState<boolean>(true);
  const [syncRefreshTick, setSyncRefreshTick] = useState<number>(0);
  const [failedBoardsCount, setFailedBoardsCount] = useState<number>(0);
  const [importingCached, setImportingCached] = useState(false);
  const [livePushStatus, setLivePushStatus] = useState<LivePushStatusResponse | null>(null);
  const [pushingLive, setPushingLive] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "errors" | "database" | "traffic">("overview");
  const [keepDays, setKeepDays] = useState<number>(3);
  const [fetchModalOpen, setFetchModalOpen] = useState(false);
  const [fetchJob, setFetchJob] = useState<FetchJobStatusResponse | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [adminUsernameInput, setAdminUsernameInput] = useState("");
  const [adminPasswordInput, setAdminPasswordInput] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);
  const [form] = Form.useForm();

  useEffect(() => {
    return () => {
      if (pollTimerRef.current !== null) {
        window.clearInterval(pollTimerRef.current);
      }
    };
  }, []);

  const todayStr = dayjs().format("YYYY-MM-DD");
  const tomorrowStr = dayjs().add(1, "day").format("YYYY-MM-DD");
  const selectedPreset =
    selectedDate === todayStr ? "today" : selectedDate === tomorrowStr ? "tomorrow" : "custom";

  useEffect(() => {
    const qTab = searchParams.get("tab") as "overview" | "errors" | "database" | "traffic" | null;
    if (qTab && ["overview", "errors", "database", "traffic"].includes(qTab)) {
      setActiveTab(qTab);
      return;
    }
    if (location.state && (location.state as { tab?: "overview" | "errors" | "database" | "traffic" }).tab) {
      const sTab = (location.state as { tab: "overview" | "errors" | "database" | "traffic" }).tab;
      if (["overview", "errors", "database", "traffic"].includes(sTab)) {
        setActiveTab(sTab);
      }
    }
  }, [location.state, searchParams]);

  function switchTab(tab: "overview" | "errors" | "database" | "traffic") {
    setActiveTab(tab);
    setSearchParams({ tab }, { replace: true });
  }

  useEffect(() => {
    void checkAuth();
  }, []);

  async function checkAuth() {
    try {
      const status = await getAdminAuthStatus();
      setAuthRequired(status.auth_required);
      setAuthenticated(status.authenticated);
      if (!status.auth_required || status.authenticated) {
        await loadMetadata();
      }
    } catch {
      setAuthRequired(true);
      setAuthenticated(false);
    } finally {
      setAuthChecked(true);
    }
  }

  async function handleAdminLogin() {
    if (!adminUsernameInput.trim() || !adminPasswordInput.trim()) {
      message.warning("Enter both admin username and password.");
      return;
    }
    setLoginLoading(true);
    try {
      await loginAdmin(adminUsernameInput.trim(), adminPasswordInput);
      setAuthenticated(true);
      setAdminPasswordInput("");
      message.success("Signed in to Admin Operations");
      await loadMetadata();
    } catch (err: any) {
      message.error(err?.response?.data?.detail || "Invalid admin username or password.");
    } finally {
      setLoginLoading(false);
    }
  }

  function handleAdminLogout() {
    void logoutAdmin();
    setAuthenticated(false);
    message.info("Signed out of EasyCourts Admin Operations");
  }

  useEffect(() => {
    if (!authChecked || (authRequired && !authenticated)) return;
    void loadStoredForDate(selectedDate);
    void getEcourtsSyncBoards(selectedDate)
      .then((res) => setFailedBoardsCount(res.failed || 0))
      .catch(() => setFailedBoardsCount(0));
  }, [selectedDate, authChecked, authRequired, authenticated, syncRefreshTick]);

  async function loadStoredForDate(dateStr: string) {
    try {
      const existing = await getStoredCollection(dateStr);
      onFetchComplete(existing ?? null);
    } catch {
      onFetchComplete(null);
    }
  }

  async function loadMetadata() {
    try {
      const [ch, dist, dates, complexes, cachedDates, pushStatus] = await Promise.all([
        getChannels(),
        getDistricts(),
        getStoredDates(),
        getEcourtsComplexes().catch(() => []),
        getEcourtsCachedDates().catch(() => []),
        getLivePushStatus().catch(() => null),
      ]);
      setChannels(ch);
      setDistricts(dist);
      setStoredDates(dates);
      setEcourtsComplexes(complexes);
      setEcourtsCachedDates(cachedDates);
      setLivePushStatus(pushStatus);
    } catch {
      message.error("Failed to load channel feeds or districts.");
    }
  }

  async function handleImportCachedEcourts(dateStr: string) {
    setImportingCached(true);
    try {
      const res = await importEcourtsCachedDate(dateStr, complexKey);
      onDateChange(dateStr);
      onFetchComplete(res);
      await loadMetadata();
      message.success(`Loaded ${res.records_extracted} cached eCourts cases for ${dateStr}`);
    } catch {
      message.error(`Failed to import cached eCourts data for ${dateStr}`);
    } finally {
      setImportingCached(false);
    }
  }

  async function handlePushToLive() {
    if (!livePushStatus?.configured) {
      message.warning(
        "Add LIVE_DATABASE_URL (your Prisma Postgres Direct TCP URL) to backend/.env and restart the local backend first."
      );
      return;
    }
    if (!storedDates.includes(selectedDate)) {
      message.warning(`No saved cases locally for ${selectedDate}. Fetch or load ${selectedDate} first.`);
      return;
    }
    setPushingLive(true);
    try {
      const res = await pushDateToLive(selectedDate, 4);
      const count = res.pushed[0]?.records ?? 0;
      const prunedNote =
        res.pruned_dates.length > 0 ? ` (pruned ${res.pruned_dates.length} old live day(s))` : "";
      message.success(`Pushed ${count.toLocaleString()} cases for ${selectedDate} to live DB${prunedNote}`);
    } catch (err: any) {
      message.error(err?.response?.data?.detail || "Failed to push date to live database.");
    } finally {
      setPushingLive(false);
    }
  }

  async function _runTrackedFetchJob(
    starter: () => Promise<FetchJobStatusResponse>
  ) {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }

    setLoading(true);
    setFetchModalOpen(true);
    setFetchJob({
      job_id: "",
      hearing_date: selectedDate,
      status: "running",
      percent: 3,
      stage: "Starting fetch job",
      detail: `Connecting to backend for ${selectedDate}...`,
      completed_items: 0,
      total_items: 0,
      records_found: 0,
    });

    try {
      const initialJob = await starter();
      setFetchJob(initialJob);

      pollTimerRef.current = window.setInterval(async () => {
        try {
          const status = await getFetchCauseListStatus(initialJob.job_id);
          setFetchJob(status);

          if (status.status === "completed") {
            if (pollTimerRef.current !== null) {
              window.clearInterval(pollTimerRef.current);
              pollTimerRef.current = null;
            }
            setLoading(false);
            setSyncRefreshTick((t) => t + 1);
            if (status.result) {
              onFetchComplete(status.result);
              await loadMetadata();
              const hasWarnings =
                !status.result.is_complete ||
                status.result.warnings.length > 0 ||
                (!status.result.is_demo_data &&
                  status.result.total_channels_checked > 0 &&
                  status.result.records_extracted === 0);

              if (hasWarnings) {
                message.warning(
                  `Fetched ${status.result.records_extracted} cases for ${selectedDate}, but some cause lists had loading issues.`
                );
              } else {
                message.success(
                  `Successfully collected ${status.result.records_extracted} cases for ${selectedDate}`
                );
                window.setTimeout(() => {
                  setFetchModalOpen(false);
                }, 900);
              }
            } else {
              window.setTimeout(() => {
                setFetchModalOpen(false);
              }, 900);
            }
          } else if (status.status === "failed") {
            if (pollTimerRef.current !== null) {
              window.clearInterval(pollTimerRef.current);
              pollTimerRef.current = null;
            }
            setLoading(false);
            setSyncRefreshTick((t) => t + 1);
            message.error(`Failed to fetch cause lists: ${status.error || "Unknown error"}`);
          }
        } catch (pollErr: any) {
          if (pollTimerRef.current !== null) {
            window.clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
          }
          setLoading(false);
          const detail = pollErr?.response?.data?.detail || pollErr?.message || "Lost connection while polling status";
          setFetchJob((prev) =>
            prev
              ? { ...prev, status: "failed", stage: "Fetch interrupted", error: detail, detail }
              : null
          );
          message.error(`Failed to fetch cause lists: ${detail}`);
        }
      }, 600);
    } catch (err: any) {
      setLoading(false);
      const detail = err?.response?.data?.detail || err?.message || "Unknown error";
      setFetchJob((prev) =>
        prev ? { ...prev, status: "failed", stage: "Failed to start", error: detail, detail } : null
      );
      message.error(`Failed to fetch cause lists: ${detail}`);
    }
  }

  async function handleFetch() {
    await _runTrackedFetchJob(() =>
      startFetchCauseList(selectedDate, undefined, {
        source: collectionSource,
        complexKey,
        fullScan,
        resume: resumeCheckpoints,
      })
    );
  }

  async function handleRetryFailedBoards(targetDate = selectedDate) {
    await _runTrackedFetchJob(() => retryFailedEcourtsBoards(targetDate, complexKey));
  }

  async function handleRetrySingleBoard(
    targetDate: string,
    board: {
      complex_key: string;
      est_code: string;
      court_no: string;
      list_type: string;
    }
  ) {
    await _runTrackedFetchJob(() =>
      retrySingleEcourtsBoard({
        hearingDate: targetDate,
        complexKey: board.complex_key,
        estCode: board.est_code,
        courtNo: board.court_no,
        listType: board.list_type,
      })
    );
  }

  async function handleDeleteDay(dateStr: string) {
    setLoading(true);
    try {
      const res = await deleteDay(dateStr);
      message.success(`Deleted ${res.deleted_records} records for ${dateStr}`);
      if (dateStr === selectedDate) {
        onFetchComplete(null);
      }
      await loadMetadata();
    } catch {
      message.error(`No saved data found or failed to delete ${dateStr}`);
    } finally {
      setLoading(false);
    }
  }

  async function handlePurgeOldDays() {
    setLoading(true);
    try {
      const res = await purgeOldDays(keepDays);
      if (res.deleted_dates.length === 0 && res.deleted_records === 0) {
        message.info(`No days older than ${keepDays} days found (cutoff: ${res.cutoff_date})`);
      } else {
        message.success(
          `Purged ${res.deleted_dates.length} old day(s) (${res.deleted_records} records) before ${res.cutoff_date}`
        );
        if (res.deleted_dates.includes(selectedDate)) {
          onFetchComplete(null);
        }
        await loadMetadata();
      }
    } catch {
      message.error("Failed to purge old days.");
    } finally {
      setLoading(false);
    }
  }

  async function handleAddChannel(values: {
    name: string;
    username_or_link: string;
    district?: string;
    court_name?: string;
    access_type: ChannelAccessType;
  }) {
    try {
      await addChannel({
        name: values.name,
        username_or_link: values.username_or_link,
        district: values.district || "",
        court_name: values.court_name || "",
        access_type: values.access_type,
      });
      message.success("Channel feed registered");
      setModalOpen(false);
      form.resetFields();
      await loadMetadata();
    } catch {
      message.error("Could not register channel feed");
    }
  }

  async function handleDeleteChannel(id: string) {
    try {
      await deleteChannel(id);
      message.success("Channel removed");
      await loadMetadata();
    } catch {
      message.error("Failed to remove channel");
    }
  }

  const statusBadge = (status: ChannelResult["status"]) => {
    switch (status) {
      case "success":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span> Success
          </span>
        );
      case "empty":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-600 border border-slate-200">
            <span className="w-1.5 h-1.5 rounded-full bg-slate-400"></span> No List
          </span>
        );
      case "failed":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-rose-50 text-rose-700 border border-rose-200">
            <span className="w-1.5 h-1.5 rounded-full bg-rose-500"></span> Failed
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-amber-50 text-amber-700 border border-amber-200">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-500"></span> Unconfigured
          </span>
        );
    }
  };

  if (authChecked && authRequired && !authenticated) {
    return (
      <div className="max-w-md mx-auto mt-16 bg-white rounded-2xl border border-slate-200/80 p-7 shadow-xs space-y-5">
        <div className="flex items-center gap-3">
          <EasyCourtsLogo size={40} className="shrink-0 shadow-xs" />
          <div>
            <h1 className="text-base font-bold text-slate-900 m-0">
              EasyCourts Admin Operations Sign-In
            </h1>
            <p className="text-xs text-slate-500 m-0 mt-0.5">
              Enter your administrator password to manage feeds, fetch lists, or access PostgreSQL tools.
            </p>
          </div>
        </div>

        <div className="space-y-3">
          <Input
            size="large"
            placeholder="Admin username (admin)"
            value={adminUsernameInput}
            onChange={(e) => setAdminUsernameInput(e.target.value)}
            onPressEnter={handleAdminLogin}
            className="text-xs"
          />
          <Input.Password
            size="large"
            placeholder="Admin password"
            value={adminPasswordInput}
            onChange={(e) => setAdminPasswordInput(e.target.value)}
            onPressEnter={handleAdminLogin}
            className="text-xs"
          />
          <Button
            type="primary"
            block
            loading={loginLoading}
            onClick={handleAdminLogin}
            className="bg-slate-900 hover:bg-slate-800 text-white font-semibold"
          >
            Unlock Admin Dashboard
          </Button>
        </div>

        <div className="pt-2 border-t border-slate-100 text-center">
          <a href="/" className="text-xs text-slate-500 hover:text-slate-900 no-underline">
            ← Go to Public Cause List
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Page Title & Context Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 m-0">
            Admin Operations & Feed Ingestion
          </h1>
          <p className="text-xs text-slate-500 mt-1 mb-0">
            Manage Karnataka judiciary Telegram feeds, trigger automated scraping, upload raw documents, and monitor ingestion health.
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {authRequired && (
            <Button
              icon={<LogOut size={14} />}
              onClick={handleAdminLogout}
              className="border-slate-200 text-slate-600 hover:text-rose-700 font-medium"
            >
              Sign Out
            </Button>
          )}
          <a href="/" target="_blank" rel="noreferrer">
            <Button
              icon={<ListFilter size={14} />}
              className="border-slate-200 text-slate-700 hover:text-slate-900 font-medium"
            >
              Public Cause List
            </Button>
          </a>
          <Button
            icon={<TableIcon size={14} />}
            onClick={() => switchTab("database")}
            className={
              activeTab === "database"
                ? "bg-slate-900 text-white hover:bg-slate-800"
                : "border-slate-200 text-slate-700 hover:text-slate-900 font-medium"
            }
          >
            Verify DB
          </Button>
          <Button
            icon={<RefreshCw size={14} className={loading ? "animate-spin" : ""} />}
            loading={loading}
            onClick={handleFetch}
            className="border-slate-200 text-slate-700 hover:text-slate-900 font-medium"
          >
            Sync Feeds
          </Button>
          <Button
            type="primary"
            icon={<Plus size={14} />}
            onClick={() => setModalOpen(true)}
            className="bg-slate-900 hover:bg-slate-800 text-white"
          >
            Add Channel
          </Button>
        </div>
      </div>

      <ChannelStatusBanner
        data={latestFetch}
        onRetryFetch={handleFetch}
        onOpenUpload={() => switchTab("overview")}
        onOpenChannels={() => switchTab("overview")}
      />

      {/* Main Grid: Left Sub-Nav + Two Hero Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Sub-Nav Navigation Bar */}
        <div className="lg:col-span-3 space-y-4">
          <div className="bg-white rounded-2xl border border-slate-200/80 p-3 shadow-xs">
            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400 px-3 py-2">
              ADMIN CONTROLS
            </div>
            <nav className="space-y-1">
              <button
                onClick={() => switchTab("overview")}
                className={`w-full flex items-center justify-between px-3 py-2 text-xs font-medium rounded-xl transition-all ${activeTab === "overview"
                    ? "bg-slate-100/90 text-slate-900 font-semibold"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
              >
                <div className="flex items-center gap-2.5">
                  <Database size={15} className="text-slate-500" />
                  <span>Daily Overview</span>
                </div>
                {latestFetch && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-slate-200 text-slate-700 font-semibold">
                    {latestFetch.records_extracted}
                  </span>
                )}
              </button>

              <button
                onClick={() => switchTab("errors")}
                className={`w-full flex items-center justify-between px-3 py-2 text-xs font-medium rounded-xl transition-all ${activeTab === "errors"
                    ? "bg-slate-100/90 text-slate-900 font-semibold"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
              >
                <div className="flex items-center gap-2.5">
                  <AlertTriangle size={15} className={failedBoardsCount > 0 ? "text-rose-500" : "text-slate-500"} />
                  <span>Errors & Diagnostics</span>
                </div>
                {failedBoardsCount > 0 && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-rose-50 text-rose-700 font-semibold border border-rose-200/70">
                    {failedBoardsCount}
                  </span>
                )}
              </button>

              <button
                onClick={() => switchTab("database")}
                className={`w-full flex items-center justify-between px-3 py-2 text-xs font-medium rounded-xl transition-all ${activeTab === "database"
                    ? "bg-slate-100/90 text-slate-900 font-semibold"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
              >
                <div className="flex items-center gap-2.5">
                  <TableIcon size={15} className="text-slate-500" />
                  <span>Database Viewer</span>
                </div>
                <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200/60">
                  Postgres
                </span>
              </button>

              <button
                onClick={() => switchTab("traffic")}
                className={`w-full flex items-center justify-between px-3 py-2 text-xs font-medium rounded-xl transition-all ${activeTab === "traffic"
                    ? "bg-slate-100/90 text-slate-900 font-semibold"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
              >
                <div className="flex items-center gap-2.5">
                  <Activity size={15} className="text-slate-500" />
                  <span>Traffic &amp; SEO</span>
                </div>
                <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold border border-slate-200/80">
                  Stats
                </span>
              </button>
            </nav>

            <div className="flex items-center justify-between px-3 pt-5 pb-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                SAVED ARCHIVES
              </span>
              {storedDates.length > 0 && (
                <Popconfirm
                  title={`Delete all days older than ${keepDays} days?`}
                  description={
                    <div className="space-y-2 pt-1">
                      <div className="text-xs text-slate-500">
                        Removes collections & cases older than the selected retention window.
                      </div>
                      <Select
                        size="small"
                        value={keepDays}
                        onChange={setKeepDays}
                        className="w-full"
                        options={[
                          { label: "Keep last 3 days", value: 3 },
                          { label: "Keep last 7 days", value: 7 },
                          { label: "Keep last 14 days", value: 14 },
                          { label: "Keep last 30 days", value: 30 },
                        ]}
                      />
                    </div>
                  }
                  onConfirm={handlePurgeOldDays}
                  okText="Purge Old Days"
                  okButtonProps={{ danger: true }}
                >
                  <button
                    className="text-[10px] font-semibold text-rose-600 hover:text-rose-700 hover:bg-rose-50 px-1.5 py-0.5 rounded transition-colors"
                    title="Delete days older than retention window"
                  >
                    Purge &gt;{keepDays}d
                  </button>
                </Popconfirm>
              )}
            </div>
            <div className="px-3 pb-2 flex flex-col gap-1 max-h-48 overflow-y-auto">
              {storedDates.length === 0 ? (
                <span className="text-xs text-slate-400 italic">No saved dates yet</span>
              ) : (
                storedDates.map((d) => (
                  <div
                    key={d}
                    className={`group flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs transition-colors ${d === selectedDate
                        ? "bg-slate-900 text-white font-medium"
                        : "text-slate-600 hover:bg-slate-100"
                      }`}
                  >
                    <button
                      onClick={() => onDateChange(d)}
                      className="flex-1 flex items-center gap-1.5 text-left bg-transparent border-0 p-0 cursor-pointer text-inherit font-inherit"
                    >
                      <span>{d}</span>
                      {d === selectedDate && <Check size={12} />}
                    </button>
                    <Popconfirm
                      title={`Delete ${d}?`}
                      description="This permanently removes all cause list cases and runs for this date."
                      onConfirm={() => handleDeleteDay(d)}
                      okText="Delete Day"
                      okButtonProps={{ danger: true }}
                    >
                      <button
                        onClick={(e) => e.stopPropagation()}
                        title={`Delete ${d}`}
                        className={`p-0.5 rounded transition-colors bg-transparent border-0 cursor-pointer ${
                          d === selectedDate
                            ? "text-slate-300 hover:text-rose-300"
                            : "text-slate-400 opacity-0 group-hover:opacity-100 hover:text-rose-600"
                        }`}
                      >
                        <Trash2 size={12} />
                      </button>
                    </Popconfirm>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Center & Right Hero Cards */}
        <div className="lg:col-span-9 space-y-5">
          {activeTab === "database" ? (
            <DbVerificationViewer />
          ) : activeTab === "traffic" ? (
            <TrafficAnalyticsViewer />
          ) : activeTab === "errors" ? (
            <ErrorsDiagnosticsViewer
              selectedDate={selectedDate}
              onDateChange={onDateChange}
              complexes={ecourtsComplexes}
              refreshSignal={syncRefreshTick}
              retrying={loading}
              onRetryAllFailed={(d) => void handleRetryFailedBoards(d)}
              onRetrySingleBoard={(d, b) => void handleRetrySingleBoard(d, b)}
            />
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-12 gap-5">
            {/* Center Hero Card (Reference: "Next payout" card) */}
            <div className="md:col-span-7 bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 m-0">
                      Daily Cause List
                    </h3>
                    <p className="text-[11px] text-slate-400 m-0 mt-0.5">
                      Hearing schedule for Karnataka judiciary
                    </p>
                  </div>
                  <span className="text-[11px] font-medium text-slate-500 bg-slate-50 border border-slate-200/80 rounded-lg px-2.5 py-1 flex items-center gap-1.5">
                    <Calendar size={13} className="text-slate-400" />
                    {dayjs(selectedDate).format("ddd, MMM D, YYYY")}
                  </span>
                </div>

                <div className="mt-4">
                  <div className="text-3xl font-extrabold tracking-tight text-slate-900">
                    {latestFetch ? `${latestFetch.records_extracted} Cases` : "0 Cases"}
                  </div>
                  <div className="text-xs text-slate-500 mt-1 flex items-center gap-2">
                    <span>
                      {latestFetch?.records_requiring_verification && latestFetch.records_requiring_verification > 0 ? (
                        <span className="text-amber-600 font-medium">
                          {latestFetch.records_requiring_verification} cases require manual check
                        </span>
                      ) : (
                        <span className="text-emerald-600 font-medium">
                          All cases validated & indexed
                        </span>
                      )}
                    </span>
                  </div>
                </div>

                {/* 3-Step Progress Pipeline */}
                <div className="mt-5 pt-4 border-t border-slate-100 grid grid-cols-3 gap-2 text-center">
                  <div>
                    <div className="flex items-center justify-center mb-1">
                      <div className="w-5 h-5 rounded-full bg-emerald-50 text-emerald-600 border border-emerald-200 flex items-center justify-center text-[10px]">
                        ✓
                      </div>
                    </div>
                    <div className="text-[11px] font-semibold text-slate-800">Feeds Scanned</div>
                    <div className="text-[10px] text-slate-400">
                      {latestFetch ? `${latestFetch.total_channels_checked} Channels` : "Ready"}
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-center mb-1">
                      <div className="w-5 h-5 rounded-full bg-blue-50 text-blue-600 border border-blue-200 flex items-center justify-center text-[10px]">
                        •
                      </div>
                    </div>
                    <div className="text-[11px] font-semibold text-slate-800">Docs Parsed</div>
                    <div className="text-[10px] text-slate-400">
                      {latestFetch ? `${latestFetch.documents_downloaded} Files` : "0 Files"}
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-center mb-1">
                      <div className="w-5 h-5 rounded-full bg-slate-50 text-slate-600 border border-slate-200 flex items-center justify-center text-[10px]">
                        ○
                      </div>
                    </div>
                    <div className="text-[11px] font-semibold text-slate-800">Deduplicated</div>
                    <div className="text-[10px] text-slate-400">Local DB Ready</div>
                  </div>
                </div>
              </div>

              {/* Previous saved dates pill bar */}
              {storedDates.length > 0 && (
                <div className="mt-5 pt-3 border-t border-slate-100 flex items-center gap-2 overflow-x-auto">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 shrink-0">
                    PREVIOUS
                  </span>
                  <div className="flex items-center gap-1.5">
                    {storedDates.slice(0, 4).map((d) => (
                      <button
                        key={d}
                        onClick={() => onDateChange(d)}
                        className={`text-[11px] px-2 py-0.5 rounded-md transition-colors ${d === selectedDate
                            ? "bg-slate-900 text-white font-medium"
                            : "bg-slate-100 hover:bg-slate-200 text-slate-600"
                          }`}
                      >
                        {d}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Right Status Card: Source Feeds */}
            <div className="md:col-span-5 bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 m-0">
                    Source Feeds
                  </h3>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span> Hybrid Active
                  </span>
                </div>

                <div className="mt-3 flex items-start gap-3 bg-slate-50/80 rounded-xl p-3 border border-slate-100">
                  <div className="w-9 h-9 rounded-lg bg-slate-900 text-white flex items-center justify-center shrink-0 shadow-xs">
                    <Globe size={18} />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-slate-900">
                      Bengaluru eCourts Web Scraper
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Primary Web Engine + Telegram Backup
                    </div>
                  </div>
                </div>

                <div className="mt-3.5 space-y-2 text-xs">
                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-400">eCourts Complexes</span>
                    <span className="font-semibold text-slate-800">
                      {ecourtsComplexes.length || 6} Complexes
                    </span>
                  </div>
                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-400">Telegram Backup</span>
                    <span className="font-semibold text-slate-800">
                      {channels.length} {channels.length === 1 ? "Channel" : "Channels"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-400">Parsing Engine</span>
                    <span className="font-semibold text-slate-800">eCourts, PDF, Excel, OCR</span>
                  </div>
                  <div className="flex items-center justify-between py-1">
                    <span className="text-slate-400">Deduplication</span>
                    <span className="font-semibold text-emerald-700">Fuzzy Match Active</span>
                  </div>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                <button
                  onClick={() => setModalOpen(true)}
                  className="text-slate-700 hover:text-slate-900 font-medium inline-flex items-center gap-1 bg-transparent border-0 p-0 cursor-pointer"
                >
                  <Plus size={13} /> Add backup channel
                </button>
                <span className="text-[11px] text-slate-400 flex items-center gap-1">
                  <ShieldCheck size={13} className="text-emerald-600" /> Unified PostgreSQL
                </span>
              </div>
            </div>
          </div>

          {/* Settings & Schedule Card (Reference: "Payout settings" card) */}
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900 m-0">Collection Schedule</h3>
                <p className="text-xs text-slate-500 m-0 mt-0.5">
                  Pick a target hearing date to automatically collect, parse, and structure proceedings.
                </p>
              </div>
              <span className="text-[11px] text-slate-400 flex items-center gap-1">
                <Check size={12} className="text-emerald-600" /> All changes saved
              </span>
            </div>

            {/* Radio preset selector pills (Daily / Weekly / Monthly style in screenshot) */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <button
                type="button"
                onClick={() => onDateChange(todayStr)}
                className={`p-3.5 rounded-xl border text-left transition-all ${selectedPreset === "today"
                    ? "border-slate-900 bg-slate-50/60 ring-1 ring-slate-900"
                    : "border-slate-200 hover:border-slate-300 bg-white"
                  }`}
              >
                <div className="flex items-center gap-2">
                  <div
                    className={`w-3.5 h-3.5 rounded-full border flex items-center justify-center ${selectedPreset === "today" ? "border-slate-900" : "border-slate-300"
                      }`}
                  >
                    {selectedPreset === "today" && (
                      <div className="w-1.5 h-1.5 rounded-full bg-slate-900" />
                    )}
                  </div>
                  <span className="text-xs font-semibold text-slate-900">Today's List</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-1 pl-5">
                  {dayjs(todayStr).format("MMM D, YYYY")} • Current proceedings
                </div>
              </button>

              <button
                type="button"
                onClick={() => onDateChange(tomorrowStr)}
                className={`p-3.5 rounded-xl border text-left transition-all ${selectedPreset === "tomorrow"
                    ? "border-slate-900 bg-slate-50/60 ring-1 ring-slate-900"
                    : "border-slate-200 hover:border-slate-300 bg-white"
                  }`}
              >
                <div className="flex items-center gap-2">
                  <div
                    className={`w-3.5 h-3.5 rounded-full border flex items-center justify-center ${selectedPreset === "tomorrow" ? "border-slate-900" : "border-slate-300"
                      }`}
                  >
                    {selectedPreset === "tomorrow" && (
                      <div className="w-1.5 h-1.5 rounded-full bg-slate-900" />
                    )}
                  </div>
                  <span className="text-xs font-semibold text-slate-900">Tomorrow (Advance)</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-1 pl-5">
                  {dayjs(tomorrowStr).format("MMM D, YYYY")} • Next day list
                </div>
              </button>

              <div
                className={`p-3.5 rounded-xl border text-left transition-all ${selectedPreset === "custom"
                    ? "border-slate-900 bg-slate-50/60 ring-1 ring-slate-900"
                    : "border-slate-200 hover:border-slate-300 bg-white"
                  }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <div
                    className={`w-3.5 h-3.5 rounded-full border flex items-center justify-center ${selectedPreset === "custom" ? "border-slate-900" : "border-slate-300"
                      }`}
                  >
                    {selectedPreset === "custom" && (
                      <div className="w-1.5 h-1.5 rounded-full bg-slate-900" />
                    )}
                  </div>
                  <span className="text-xs font-semibold text-slate-900">Custom Hearing Date</span>
                </div>
                <DatePicker
                  className="w-full text-xs"
                  size="small"
                  value={dayjs(selectedDate)}
                  onChange={(d) => {
                    if (d) {
                      onDateChange(d.format("YYYY-MM-DD"));
                    }
                  }}
                  allowClear={false}
                />
              </div>
            </div>

            {ecourtsCachedDates.length > 0 && (
              <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Cached eCourts DB:
                </span>
                {ecourtsCachedDates.slice(0, 6).map((item) => (
                  <Button
                    key={item.date}
                    size="small"
                    loading={importingCached}
                    onClick={() => handleImportCachedEcourts(item.date)}
                    className="text-[11px] border-slate-200 text-slate-700"
                  >
                    Load {item.date} ({item.count.toLocaleString()})
                  </Button>
                ))}
              </div>
            )}

            {/* Quick Action Buttons */}
            <div className="pt-2 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100">
              <div className="flex items-center gap-2 flex-wrap">
                <Button
                  type="primary"
                  icon={<RefreshCw size={14} className={loading ? "animate-spin" : ""} />}
                  loading={loading}
                  onClick={handleFetch}
                  className="bg-slate-900 hover:bg-slate-800 text-white px-4"
                >
                  Fetch Cause Lists for {selectedDate}
                </Button>

                <Upload
                  showUploadList={false}
                  accept=".pdf,.xlsx,.xls,.csv,.png,.jpg,.jpeg"
                  customRequest={async ({ file, onSuccess, onError }) => {
                    try {
                      const res = await uploadCauseListFile(selectedDate, file as File);
                      onFetchComplete(res);
                      await loadMetadata();
                      message.success("File parsed and indexed into cause list");
                      onSuccess?.(res);
                    } catch (err) {
                      message.error("Failed to parse file");
                      onError?.(err as Error);
                    }
                  }}
                >
                  <Button icon={<UploadIcon size={14} />}>Upload Document (PDF / Excel)</Button>
                </Upload>

                {!livePushStatus?.is_production && (
                  <Button
                    icon={<CloudUpload size={14} />}
                    loading={pushingLive}
                    onClick={() => void handlePushToLive()}
                    className={
                      livePushStatus?.configured
                        ? "border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 font-semibold"
                        : "border-slate-200 text-slate-500 hover:text-slate-800"
                    }
                    title={
                      livePushStatus?.configured
                        ? `Push ${selectedDate} from local DB directly to live Prisma Postgres`
                        : "Set LIVE_DATABASE_URL in backend/.env to enable 1-click push to live Prisma DB"
                    }
                  >
                    Push {selectedDate} to Live DB
                  </Button>
                )}

                {storedDates.includes(selectedDate) && (
                  <Popconfirm
                    title={`Delete all data for ${selectedDate}?`}
                    description="All parsed cases and collection metadata for this hearing date will be removed from PostgreSQL."
                    onConfirm={() => handleDeleteDay(selectedDate)}
                    okText="Delete Day"
                    okButtonProps={{ danger: true }}
                  >
                    <Button
                      danger
                      icon={<Trash2 size={14} />}
                      loading={loading}
                    >
                      Delete Day
                    </Button>
                  </Popconfirm>
                )}
              </div>

              <span className="text-xs text-slate-400">
                Daily Auto-Fetch: <strong className="text-slate-600 font-medium">5:00 PM IST (D-1)</strong>
              </span>
            </div>
          </div>

          {/* Sequential Data Fetch & Auto-Fetch Everyday (IST) */}
          <EcourtsSyncPanel
            selectedDate={selectedDate}
            onDateChange={onDateChange}
            complexes={ecourtsComplexes}
            collectionSource={collectionSource}
            onCollectionSourceChange={setCollectionSource}
            complexKey={complexKey}
            onComplexKeyChange={setComplexKey}
            fullScan={fullScan}
            onFullScanChange={setFullScan}
            resume={resumeCheckpoints}
            onResumeChange={setResumeCheckpoints}
            loadingFetch={loading}
            refreshSignal={syncRefreshTick}
            onStartFetch={handleFetch}
            onRetryFailed={() => void handleRetryFailedBoards(selectedDate)}
            onViewErrors={() => switchTab("errors")}
            onAutoSyncCompleted={async (targetDateIso) => {
              await loadMetadata();
              if (targetDateIso) {
                onDateChange(targetDateIso);
                await loadStoredForDate(targetDateIso);
              }
            }}
          />

          {/* Collection Breakdown by Channel Table */}
          {latestFetch && latestFetch.channel_results.length > 0 && (
            <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900 m-0">
                    Channel Collection Details
                  </h3>
                  <p className="text-xs text-slate-500 m-0 mt-0.5">
                    Messages scanned, files downloaded, and records parsed for {selectedDate}
                  </p>
                </div>
              </div>

              <Table
                rowKey="channel_id"
                dataSource={latestFetch.channel_results}
                pagination={false}
                size="small"
                columns={[
                  {
                    title: "Channel",
                    dataIndex: "channel_name",
                    render: (v) => <span className="font-semibold text-slate-800">{v}</span>,
                  },
                  {
                    title: "District",
                    dataIndex: "district",
                    render: (v) => v || <span className="text-slate-400">-</span>,
                  },
                  {
                    title: "Status",
                    dataIndex: "status",
                    render: statusBadge,
                  },
                  {
                    title: "Messages",
                    dataIndex: "messages_scanned",
                    align: "right",
                  },
                  {
                    title: "Docs",
                    dataIndex: "documents_downloaded",
                    align: "right",
                  },
                  {
                    title: "Cases Extracted",
                    dataIndex: "records_extracted",
                    align: "right",
                    render: (v) => (
                      <span className="font-semibold text-slate-900">{v}</span>
                    ),
                  },
                  {
                    title: "Notes",
                    dataIndex: "error",
                    render: (v) =>
                      v ? (
                        <span className="text-rose-600 text-[11px]">{v}</span>
                      ) : (
                        <span className="text-slate-400 text-xs">OK</span>
                      ),
                  },
                ]}
              />
            </div>
          )}

          {/* Configured Telegram Channels Card */}
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900 m-0">
                  Configured Telegram Channels
                </h3>
                <p className="text-xs text-slate-500 m-0 mt-0.5">
                  Telegram public and private groups monitored for daily court rosters.
                </p>
              </div>
              <Button
                size="small"
                icon={<Plus size={14} />}
                onClick={() => setModalOpen(true)}
                className="text-xs"
              >
                Add Channel
              </Button>
            </div>

            <Table
              rowKey="id"
              dataSource={channels}
              pagination={false}
              size="small"
              locale={{
                emptyText: "No channels configured in .env or UI yet. (Simulated demo mode is currently active).",
              }}
              columns={[
                {
                  title: "Channel Name",
                  dataIndex: "name",
                  render: (v) => <span className="font-medium text-slate-800">{v}</span>,
                },
                {
                  title: "Handle / Link",
                  dataIndex: "username_or_link",
                  render: (v) => <code className="text-xs text-sky-700 bg-sky-50 px-1.5 py-0.5 rounded">{v}</code>,
                },
                {
                  title: "District",
                  dataIndex: "district",
                  render: (v) => v || <span className="text-slate-400">-</span>,
                },
                {
                  title: "Access",
                  dataIndex: "access_type",
                  render: (v) => (
                    <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-slate-100 text-slate-700">
                      {v}
                    </span>
                  ),
                },
                {
                  title: "Action",
                  align: "right",
                  render: (_, rec) => (
                    <Button
                      danger
                      type="text"
                      size="small"
                      icon={<Trash2 size={13} />}
                      onClick={() => handleDeleteChannel(rec.id)}
                    />
                  ),
                },
              ]}
            />
          </div>
        </>
      )}
    </div>
  </div>

      {/* Modal: Add Telegram Channel */}
      <Modal
        open={modalOpen}
        title={
          <div className="flex items-center gap-2 pb-1">
            <Send size={16} className="text-slate-700" />
            <span className="font-semibold text-slate-900">Add Telegram Court Channel</span>
          </div>
        }
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
        okText="Add Channel"
        okButtonProps={{ className: "bg-slate-900 text-white" }}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={handleAddChannel}
          initialValues={{ access_type: "public" }}
          className="pt-2"
        >
          <Form.Item
            name="name"
            label="Display Name"
            rules={[{ required: true, message: "Please provide a name" }]}
          >
            <Input placeholder="e.g. Bengaluru City Civil Cause List" />
          </Form.Item>
          <Form.Item
            name="username_or_link"
            label="Username or Invite Link"
            rules={[{ required: true, message: "Please provide a handle or link" }]}
          >
            <Input placeholder="e.g. @blr_causelist or https://t.me/+..." />
          </Form.Item>
          <Form.Item name="district" label="Default District">
            <Select
              allowClear
              showSearch
              placeholder="Select Karnataka district"
              options={districts.map((d) => ({ label: d, value: d }))}
            />
          </Form.Item>
          <Form.Item name="court_name" label="Court Name">
            <Input placeholder="e.g. Small Causes Court" />
          </Form.Item>
          <Form.Item name="access_type" label="Channel Type">
            <Select
              options={[
                { label: "Public Broadcast Channel", value: "public" },
                { label: "Private Channel (User Client is Member)", value: "private" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal: Live Fetch Progress & Diagnostics Popup */}
      {(() => {
        const fetchDiagnostics =
          fetchJob?.status === "completed" && fetchJob.result
            ? buildCollectionDiagnostics(fetchJob.result)
            : fetchJob?.status === "failed"
            ? [
                diagnoseMessage(
                  fetchJob.error || fetchJob.detail || "Unknown fetch error",
                  "fetch_failed"
                ),
              ]
            : [];
        const hasIssues = fetchDiagnostics.length > 0;

        return (
          <Modal
            open={fetchModalOpen}
            closable={fetchJob?.status !== "running"}
            maskClosable={fetchJob?.status !== "running"}
            onCancel={() => {
              if (fetchJob?.status !== "running") {
                setFetchModalOpen(false);
              }
            }}
            footer={
              fetchJob?.status === "failed" || fetchJob?.status === "completed" ? (
                <div className="flex items-center justify-end gap-2">
                  {hasIssues && (
                    <>
                      <Button
                        icon={<UploadIcon size={13} />}
                        onClick={() => {
                          setFetchModalOpen(false);
                          switchTab("overview");
                        }}
                      >
                        Manual Upload
                      </Button>
                      <Button
                        icon={<RefreshCw size={13} />}
                        onClick={handleFetch}
                      >
                        Retry Fetch
                      </Button>
                    </>
                  )}
                  <Button
                    type="primary"
                    onClick={() => setFetchModalOpen(false)}
                    className="bg-slate-900"
                  >
                    {hasIssues ? "Dismiss" : "Done"}
                  </Button>
                </div>
              ) : null
            }
            centered
            width={hasIssues ? 620 : 480}
            title={
              <div className="flex items-center gap-2.5 pb-1">
                {fetchJob?.status === "completed" && !hasIssues ? (
                  <CheckCircle2 size={18} className="text-emerald-600" />
                ) : fetchJob?.status === "completed" && hasIssues ? (
                  <AlertTriangle size={18} className="text-amber-600" />
                ) : fetchJob?.status === "failed" ? (
                  <XCircle size={18} className="text-rose-600" />
                ) : (
                  <Loader2 size={18} className="text-slate-800 animate-spin" />
                )}
                <span className="font-bold text-sm text-slate-900">
                  {fetchJob?.status === "completed" && !hasIssues
                    ? `Collection Complete — ${selectedDate}`
                    : fetchJob?.status === "completed" && hasIssues
                    ? `Completed with Alerts — ${selectedDate}`
                    : fetchJob?.status === "failed"
                    ? `Collection Failed — ${selectedDate}`
                    : `Fetching Cause Lists — ${selectedDate}`}
                </span>
              </div>
            }
          >
            <div className="space-y-4 pt-2">
              <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-4 space-y-3">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-800">
                    {fetchJob?.stage || "Initializing..."}
                  </span>
                  <span className="font-mono font-bold text-slate-700">
                    {fetchJob?.percent ?? 0}%
                  </span>
                </div>

                <Progress
                  percent={fetchJob?.percent ?? 0}
                  showInfo={false}
                  status={
                    fetchJob?.status === "failed"
                      ? "exception"
                      : fetchJob?.status === "completed"
                      ? "success"
                      : "active"
                  }
                  strokeColor={
                    fetchJob?.status === "failed"
                      ? "#e11d48"
                      : fetchJob?.status === "completed" && hasIssues
                      ? "#d97706"
                      : fetchJob?.status === "completed"
                      ? "#10b981"
                      : "#0f172a"
                  }
                />

                <div className="text-xs text-slate-500 min-h-[18px]">
                  {fetchJob?.detail || "Preparing pipeline..."}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 text-center">
                <div className="bg-white border border-slate-200/80 rounded-xl p-3">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Feeds / Halls Processed
                  </div>
                  <div className="text-base font-bold text-slate-900 mt-0.5 font-mono">
                    {fetchJob && fetchJob.total_items > 0
                      ? `${fetchJob.completed_items} / ${fetchJob.total_items}`
                      : fetchJob?.completed_items ?? 0}
                  </div>
                </div>
                <div className="bg-white border border-slate-200/80 rounded-xl p-3">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Cases Extracted
                  </div>
                  <div className="text-base font-bold text-blue-600 mt-0.5 font-mono">
                    {(fetchJob?.records_found ?? 0).toLocaleString()}
                  </div>
                </div>
              </div>

              {hasIssues && (
                <div className="bg-amber-50/70 border border-amber-200 rounded-xl p-3.5 space-y-2.5 max-h-72 overflow-y-auto">
                  <div className="flex items-center gap-2 text-xs font-bold text-amber-950">
                    <AlertTriangle size={15} className="text-amber-600 shrink-0" />
                    <span>
                      {fetchDiagnostics.length} cause list(s) had issues — How to fix:
                    </span>
                  </div>
                  <div className="space-y-2">
                    {fetchDiagnostics.map((d) => (
                      <div
                        key={d.id}
                        className="bg-white border border-slate-200/80 rounded-lg p-3 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-slate-900 flex items-center gap-1.5">
                            <Wrench
                              size={12}
                              className={
                                d.severity === "error" ? "text-rose-600" : "text-amber-600"
                              }
                            />
                            {d.title}
                          </span>
                          {d.url && (
                            <a
                              href={d.url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:underline"
                            >
                              Open Link <ExternalLink size={11} />
                            </a>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-500 font-mono break-all">
                          {d.rawMessage}
                        </div>
                        <div className="text-[11px] text-slate-700">
                          <span className="font-semibold">Why:</span> {d.cause}
                        </div>
                        <ul className="m-0 pl-4 text-[11px] text-slate-700 space-y-0.5 list-disc">
                          {d.fixSteps.map((step, idx) => (
                            <li key={idx}>{step}</li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {fetchJob?.status === "running" && (
                <div className="text-[11px] text-slate-400 text-center">
                  Fetching live Telegram channels and court-hall links. Please keep this window open.
                </div>
              )}
            </div>
          </Modal>
        );
      })()}
    </div>
  );
}
