import { lazy, Suspense, useEffect, useState } from "react";
import { Button, ConfigProvider, Drawer, Input, Modal, Spin, message } from "antd";
import dayjs from "dayjs";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Database,
  ExternalLink,
  FileSpreadsheet,
  History,
  LayoutDashboard,
  ListFilter,
  LogOut,
  Menu,
  RefreshCw,
  Search,
  Settings,
} from "lucide-react";
import {
  BrowserRouter,
  Link,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import { CauseList } from "./pages/CauseList";
import { EasyCourtsLogo } from "./components/EasyCourtsLogo";
import { MobileBottomNav, MobileHistoryButtons } from "./components/MobileBottomNav";
import { useMobileHistory } from "./hooks/useMobileHistory";
import { applyAdminSeo, applyRouteSeoAndTrack } from "./utils/seo";
import {
  getAdminAuthStatus,
  getAuditLogs,
  loginAdmin,
  logoutAdmin,
} from "./services/api";
import type { AuditLogEntry, FetchCauseListResponse } from "./types/causelist";

const Dashboard = lazy(() =>
  import("./pages/Dashboard").then((m) => ({ default: m.Dashboard }))
);
const Reports = lazy(() =>
  import("./pages/Reports").then((m) => ({ default: m.Reports }))
);
const ExcelFiller = lazy(() =>
  import("./pages/ExcelFiller").then((m) => ({ default: m.ExcelFiller }))
);

type AdminTabKey = "overview" | "fetch" | "errors" | "database" | "traffic";

/**
 * Standalone Public / Lawyer Portal layout ('/' and '/reports').
 * Contains zero Admin ingestion, database, or feed management controls.
 */
function PublicShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const { canGoBack, canGoForward, goBack, goForward } = useMobileHistory();
  const [selectedDate, setSelectedDate] = useState(dayjs().format("YYYY-MM-DD"));
  const [searchQuery, setSearchQuery] = useState("");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    applyRouteSeoAndTrack(location.pathname);
  }, [location.pathname]);

  const navItems = [
    {
      key: "/",
      label: "Cause List",
      icon: <ListFilter size={16} />,
      badge: "Roster",
    },
    {
      key: "/reports",
      label: "Analytics",
      icon: <BarChart3 size={16} />,
    },
    {
      key: "/excel-filler",
      label: "Excel Filler",
      icon: <FileSpreadsheet size={16} />,
      badge: "XLSX",
    },
  ];

  function handleQuickSearch(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" && searchQuery.trim()) {
      navigate(`/?q=${encodeURIComponent(searchQuery.trim())}`);
    }
  }

  function renderPublicSidebar() {
    return (
      <div className="flex flex-col justify-between h-full">
        <div>
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <Link
              to="/"
              onClick={() => setMobileNavOpen(false)}
              className="flex items-center gap-2.5 text-slate-900 no-underline"
            >
              <EasyCourtsLogo size={28} className="shrink-0 shadow-xs" />
              <div className="flex flex-col">
                <span className="font-bold text-sm tracking-tight text-slate-900 leading-none">
                  EasyCourts
                </span>
                <span className="text-[10px] text-slate-400 font-medium tracking-wide mt-0.5">
                  Karnataka Judiciary
                </span>
              </div>
            </Link>
            <span className="text-[10px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200/70 px-1.5 py-0.5 rounded">
              Live
            </span>
          </div>

          <div className="px-3 py-4 space-y-6">
            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                LAWYER WORKSPACE
              </div>
              <nav className="space-y-0.5">
                {navItems.map((item) => {
                  const isActive = location.pathname === item.key;
                  return (
                    <button
                      key={item.key}
                      onClick={() => {
                        navigate(item.key);
                        setMobileNavOpen(false);
                      }}
                      className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-xs font-medium transition-all ${
                        isActive
                          ? "bg-slate-100 text-slate-900 font-semibold"
                          : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                      }`}
                    >
                      <div className="flex items-center gap-2.5">
                        <span className={isActive ? "text-slate-900" : "text-slate-400"}>
                          {item.icon}
                        </span>
                        <span>{item.label}</span>
                      </div>
                      {item.badge && (
                        <span
                          className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${
                            isActive
                              ? "bg-white text-slate-800 shadow-xs"
                              : "bg-slate-100 text-slate-500"
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </nav>
            </div>
          </div>
        </div>

        <div className="p-3 m-3 bg-slate-50/80 rounded-xl border border-slate-200/70 flex items-center gap-3">
          <EasyCourtsLogo size={32} className="shrink-0" />
          <div className="overflow-hidden leading-tight flex-1">
            <div className="text-xs font-semibold text-slate-900 truncate">EasyCourts</div>
            <div className="text-[10px] text-slate-400 truncate">Public Cause List Portal</div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#f5f6f8] text-slate-800 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex w-60 bg-white border-r border-slate-200/80 flex-col justify-between shrink-0 select-none z-20">
        {renderPublicSidebar()}
      </aside>

      {/* Mobile Drawer */}
      <Drawer
        placement="left"
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        width={260}
        closable={false}
        styles={{ body: { padding: 0 } }}
      >
        {renderPublicSidebar()}
      </Drawer>

      {/* Public Main Container */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="min-h-14 bg-white border-b border-slate-200/80 px-3.5 sm:px-6 py-2 flex flex-wrap items-center justify-between gap-2.5 sticky top-0 z-10">
          <div className="flex items-center gap-2 min-w-0">
            <MobileHistoryButtons
              canGoBack={canGoBack}
              canGoForward={canGoForward}
              onBack={goBack}
              onForward={goForward}
            />
            <button
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open menu"
              className="hidden md:flex lg:hidden p-1.5 -ml-1 rounded-lg text-slate-700 hover:bg-slate-100 border border-slate-200 bg-white items-center justify-center cursor-pointer"
            >
              <Menu size={17} />
            </button>
            <div className="flex sm:hidden items-center gap-2 min-w-0">
              <EasyCourtsLogo size={24} className="shrink-0" />
              <span className="font-bold text-xs text-slate-900 truncate">
                {location.pathname === "/reports"
                  ? "Analytics"
                  : location.pathname === "/excel-filler"
                  ? "Excel Filler"
                  : "Cause List"}
              </span>
            </div>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-500">
              <span className="text-slate-400">Workspace</span>
              <ChevronRight size={13} className="text-slate-300" />
              <span className="text-slate-400">Karnataka Judiciary</span>
              <ChevronRight size={13} className="text-slate-300" />
              <span className="font-semibold text-slate-800">
                {location.pathname === "/reports"
                  ? "Analytics & Reports"
                  : location.pathname === "/excel-filler"
                  ? "Excel Sheet Case Filler"
                  : "Cause List Roster"}
              </span>
            </div>
          </div>

          <div className="w-full sm:w-auto flex items-center gap-2">
            <Input
              prefix={<Search size={13} className="text-slate-400 mr-1" />}
              placeholder="Search case, party, advocate..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={handleQuickSearch}
              size="small"
              className="w-full sm:w-64 text-xs bg-slate-50 border-slate-200 rounded-lg hover:bg-white focus:bg-white transition-colors"
            />
          </div>
        </header>

        <main className="p-3.5 sm:p-6 pb-20 md:pb-6 max-w-7xl w-full mx-auto flex-1">
          <Suspense
            fallback={
              <div className="py-20 flex items-center justify-center">
                <Spin size="large" />
              </div>
            }
          >
            <Routes>
              <Route
                path="/"
                element={
                  <CauseList
                    selectedDate={selectedDate}
                    onDateChange={setSelectedDate}
                    latestFetch={null}
                  />
                }
              />
              <Route path="/causelist" element={<Navigate to="/" replace />} />
              <Route
                path="/reports"
                element={<Reports selectedDate={selectedDate} onDateChange={setSelectedDate} />}
              />
              <Route path="/excel-filler" element={<ExcelFiller />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </main>

        <MobileBottomNav
          items={[
            {
              key: "/",
              label: "Cause List",
              icon: <ListFilter size={16} />,
              active: location.pathname === "/" || location.pathname === "/causelist",
              onClick: () => navigate("/"),
            },
            {
              key: "/reports",
              label: "Analytics",
              icon: <BarChart3 size={16} />,
              active: location.pathname === "/reports",
              onClick: () => navigate("/reports"),
            },
            {
              key: "/excel-filler",
              label: "Excel",
              icon: <FileSpreadsheet size={16} />,
              active: location.pathname === "/excel-filler",
              onClick: () => navigate("/excel-filler"),
            },
            {
              key: "more",
              label: "Menu",
              icon: <Menu size={16} />,
              active: mobileNavOpen,
              onClick: () => setMobileNavOpen(true),
            },
          ]}
        />
      </div>
    </div>
  );
}

/**
 * Standalone Admin Operations Portal ('/admin').
 * Dedicated to Telegram channel management, ingestion jobs, manual uploads, and PostgreSQL inspection.
 */
function AdminShell() {
  const location = useLocation();
  const { canGoBack, canGoForward, goBack, goForward } = useMobileHistory();
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedDate, setSelectedDate] = useState(dayjs().format("YYYY-MM-DD"));
  const [latestFetch, setLatestFetch] = useState<FetchCauseListResponse | null>(null);
  const [auditLogOpen, setAuditLogOpen] = useState(false);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditAuthError, setAuditAuthError] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  // Admin portal gate state
  const [authChecked, setAuthChecked] = useState(false);
  const [authRequired, setAuthRequired] = useState(true);
  const [authenticated, setAuthenticated] = useState(false);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [lockoutSeconds, setLockoutSeconds] = useState(0);
  const [remainingAttempts, setRemainingAttempts] = useState<number | null>(null);
  const [maxAttempts, setMaxAttempts] = useState(5);

  const tabParam = searchParams.get("tab") as AdminTabKey | null;
  const stateTab = (location.state as { tab?: AdminTabKey } | null)?.tab ?? null;
  const rawTab = tabParam || stateTab || "overview";
  const activeTab: AdminTabKey =
    rawTab === "errors" || rawTab === "database" || rawTab === "traffic"
      ? rawTab
      : "overview";

  useEffect(() => {
    applyAdminSeo();
    void verifyAuth();
  }, []);

  useEffect(() => {
    if (lockoutSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setLockoutSeconds((prev) => {
        if (prev <= 1) {
          setLoginError(null);
          void verifyAuth();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [lockoutSeconds]);

  function formatCountdown(secs: number): string {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  async function verifyAuth() {
    try {
      const status = await getAdminAuthStatus();
      setAuthRequired(status.auth_required);
      setAuthenticated(!status.auth_required || status.authenticated);
      if (typeof status.max_attempts === "number") setMaxAttempts(status.max_attempts);
      if (typeof status.remaining_attempts === "number") {
        setRemainingAttempts(status.remaining_attempts);
      }
      if (status.locked && (status.retry_after_seconds || 0) > 0) {
        setLockoutSeconds(status.retry_after_seconds || 0);
        setLoginError("Too many failed login attempts. Sign-in is temporarily locked.");
      } else {
        setLockoutSeconds(0);
      }
    } catch {
      // Fail closed on network/backend errors so admin layout never leaks
      setAuthRequired(true);
      setAuthenticated(false);
    } finally {
      setAuthChecked(true);
    }
  }

  async function handleAdminSignIn() {
    if (lockoutSeconds > 0) return;
    if (!loginUsername.trim() || !loginPassword.trim()) {
      message.warning("Enter both admin username and password.");
      return;
    }
    setLoginLoading(true);
    setLoginError(null);
    try {
      await loginAdmin(loginUsername.trim(), loginPassword);
      setAuthenticated(true);
      setLoginPassword("");
      setLockoutSeconds(0);
      setRemainingAttempts(maxAttempts);
      message.success("Signed in to Admin Console");
    } catch (err: any) {
      const status = err?.response?.status;
      const detail =
        err?.response?.data?.detail || "Invalid admin username or password.";
      setLoginError(detail);
      if (status === 429) {
        const headerRetry = parseInt(err?.response?.headers?.["retry-after"] || "0", 10);
        setLockoutSeconds(headerRetry > 0 ? headerRetry : 60);
        setRemainingAttempts(0);
      } else {
        void verifyAuth();
      }
      message.error(detail);
    } finally {
      setLoginLoading(false);
    }
  }

  function handleAdminSignOut() {
    void logoutAdmin();
    setAuthenticated(false);
    setLatestFetch(null);
    setAuditLogOpen(false);
    message.info("Signed out of EasyCourts Admin Console");
  }

  useEffect(() => {
    if (!auditLogOpen || !authenticated) return;
    setAuditLoading(true);
    setAuditAuthError(false);
    void getAuditLogs(25)
      .then((logs) => setAuditLogs(logs))
      .catch((err) => {
        if (err?.response?.status === 401) {
          setAuditAuthError(true);
        }
      })
      .finally(() => setAuditLoading(false));
  }, [auditLogOpen, authenticated]);

  function selectAdminTab(tab: AdminTabKey) {
    setSearchParams({ tab }, { replace: true });
    setMobileNavOpen(false);
  }

  function renderAdminSidebar() {
    return (
      <div className="flex flex-col justify-between h-full">
        <div>
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <Link
              to="/admin"
              onClick={() => setMobileNavOpen(false)}
              className="flex items-center gap-2.5 text-slate-900 no-underline"
            >
              <EasyCourtsLogo size={28} className="shrink-0 shadow-xs" />
              <div className="flex flex-col">
                <span className="font-bold text-sm tracking-tight text-slate-900 leading-none">
                  EasyCourts
                </span>
                <span className="text-[10px] text-slate-400 font-medium tracking-wide mt-0.5">
                  Admin Console
                </span>
              </div>
            </Link>
            <span className="text-[10px] font-semibold text-slate-700 bg-slate-100 border border-slate-200/80 px-1.5 py-0.5 rounded">
              Admin
            </span>
          </div>

          <div className="px-3 py-4 space-y-6">
            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                ADMINISTRATION & FEEDS
              </div>
              <nav className="space-y-0.5 text-xs text-slate-600">
                <button
                  onClick={() => selectAdminTab("overview")}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl transition-all ${
                    activeTab === "overview"
                      ? "bg-slate-100 text-slate-900 font-semibold"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <LayoutDashboard
                      size={15}
                      className={activeTab === "overview" ? "text-slate-900" : "text-slate-400"}
                    />
                    <span>Daily Overview</span>
                  </div>
                  {latestFetch && (
                    <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/60">
                      {latestFetch.records_extracted}
                    </span>
                  )}
                </button>
                <button
                  onClick={() => selectAdminTab("fetch")}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl transition-all ${
                    activeTab === "fetch"
                      ? "bg-slate-100 text-slate-900 font-semibold"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <RefreshCw
                      size={15}
                      className={activeTab === "fetch" ? "text-slate-900" : "text-slate-400"}
                    />
                    <span>Data Fetch</span>
                  </div>
                </button>
                <button
                  onClick={() => selectAdminTab("errors")}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl transition-all ${
                    activeTab === "errors"
                      ? "bg-slate-100 text-slate-900 font-semibold"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <AlertTriangle
                      size={15}
                      className={activeTab === "errors" ? "text-slate-900" : "text-slate-400"}
                    />
                    <span>Errors & Diagnostics</span>
                  </div>
                </button>
                <button
                  onClick={() => selectAdminTab("database")}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl transition-all ${
                    activeTab === "database"
                      ? "bg-slate-100 text-slate-900 font-semibold"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <Database
                      size={15}
                      className={activeTab === "database" ? "text-slate-900" : "text-slate-400"}
                    />
                    <span>Database Viewer</span>
                  </div>
                  <span className="text-[10px] text-slate-400 font-mono">Postgres</span>
                </button>
                <button
                  onClick={() => selectAdminTab("traffic")}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl transition-all ${
                    activeTab === "traffic"
                      ? "bg-slate-100 text-slate-900 font-semibold"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <Activity
                      size={15}
                      className={activeTab === "traffic" ? "text-slate-900" : "text-slate-400"}
                    />
                    <span>Traffic &amp; SEO</span>
                  </div>
                  <span className="text-[10px] text-emerald-700 bg-emerald-50 border border-emerald-200/60 px-1.5 py-0.5 rounded-full font-semibold">
                    Live
                  </span>
                </button>
              </nav>
            </div>

            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                LOGS & SECURITY
              </div>
              <nav className="space-y-0.5 text-xs text-slate-600">
                <button
                  onClick={() => {
                    setAuditLogOpen(true);
                    setMobileNavOpen(false);
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors"
                >
                  <BookOpen size={15} className="text-slate-400" />
                  <span>Audit Logs</span>
                </button>
                <button
                  onClick={() => {
                    setAuditLogOpen(true);
                    setMobileNavOpen(false);
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors"
                >
                  <Settings size={15} className="text-slate-400" />
                  <span>System Preferences</span>
                </button>
              </nav>
            </div>
          </div>
        </div>

        <div className="p-3 m-3 bg-slate-50/80 rounded-xl border border-slate-200/70 flex items-center gap-3">
          <EasyCourtsLogo size={32} className="shrink-0" />
          <div className="overflow-hidden leading-tight flex-1">
            <div className="text-xs font-semibold text-slate-900 truncate">Admin Console</div>
            <div className="text-[10px] text-slate-400 truncate">Ingestion & Storage</div>
          </div>
        </div>
      </div>
    );
  }

  function getAdminBreadcrumb(): string {
    switch (activeTab) {
      case "fetch":
        return "Data Fetch & Auto-Sync";
      case "errors":
        return "Errors & Diagnostics";
      case "database":
        return "PostgreSQL Database Viewer";
      case "traffic":
        return "Traffic & SEO Analytics";
      default:
        return "Admin Operations & Ingestion";
    }
  }

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-[#f5f6f8] flex items-center justify-center">
        <Spin size="large" />
      </div>
    );
  }

  if (authRequired && !authenticated) {
    return (
      <div className="min-h-screen bg-[#f5f6f8] flex items-center justify-center p-6">
        <div className="w-full max-w-md bg-white rounded-2xl border border-slate-200/90 p-7 shadow-sm space-y-6">
          <div className="flex items-center gap-3">
            <EasyCourtsLogo size={40} className="shrink-0 shadow-xs" />
            <div>
              <h1 className="text-base font-bold text-slate-900 m-0">
                EasyCourts Admin Console Sign-In
              </h1>
              <p className="text-xs text-slate-500 m-0 mt-0.5">
                Protected area. Sign in with administrator credentials to manage feeds and data.
              </p>
            </div>
          </div>

          <div className="space-y-3.5">
            {lockoutSeconds > 0 ? (
              <div className="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-800 space-y-0.5">
                <div className="font-semibold">Account Temporarily Locked</div>
                <div>
                  Too many incorrect attempts. Try again in{" "}
                  <span className="font-mono font-bold">{formatCountdown(lockoutSeconds)}</span>.
                </div>
              </div>
            ) : loginError ? (
              <div className="rounded-xl bg-amber-50 border border-amber-200 px-3.5 py-2.5 text-xs text-amber-900">
                {loginError}
              </div>
            ) : null}

            <div>
              <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 block mb-1">
                Username
              </label>
              <Input
                size="large"
                placeholder="admin"
                autoComplete="username"
                disabled={lockoutSeconds > 0}
                value={loginUsername}
                onChange={(e) => setLoginUsername(e.target.value)}
                onPressEnter={handleAdminSignIn}
                className="text-xs"
              />
            </div>

            <div>
              <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 block mb-1">
                Password
              </label>
              <Input.Password
                size="large"
                placeholder="Enter admin password"
                autoComplete="current-password"
                disabled={lockoutSeconds > 0}
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                onPressEnter={handleAdminSignIn}
                className="text-xs"
              />
            </div>

            <Button
              type="primary"
              block
              size="large"
              loading={loginLoading}
              disabled={lockoutSeconds > 0}
              onClick={handleAdminSignIn}
              className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold mt-1"
            >
              {lockoutSeconds > 0
                ? `Locked (${formatCountdown(lockoutSeconds)})`
                : "Sign In to Admin Console"}
            </Button>

            {remainingAttempts !== null && remainingAttempts < maxAttempts && lockoutSeconds === 0 && (
              <div className="text-[11px] text-center text-slate-500">
                {remainingAttempts} of {maxAttempts} attempts remaining
              </div>
            )}
          </div>

          <div className="pt-3 border-t border-slate-100 text-center">
            <a href="/" className="text-xs text-slate-500 hover:text-slate-900 no-underline">
              ← Go to Public Cause List
            </a>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#f5f6f8] text-slate-800 flex">
      {/* Desktop Admin Sidebar */}
      <aside className="hidden lg:flex w-60 bg-white border-r border-slate-200/80 flex-col justify-between shrink-0 select-none z-20">
        {renderAdminSidebar()}
      </aside>

      {/* Mobile Admin Drawer */}
      <Drawer
        placement="left"
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        width={260}
        closable={false}
        styles={{ body: { padding: 0 } }}
      >
        {renderAdminSidebar()}
      </Drawer>

      {/* Admin Main Container */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="min-h-14 bg-white border-b border-slate-200/80 px-3.5 sm:px-6 py-2 flex flex-wrap items-center justify-between gap-2 sticky top-0 z-10">
          <div className="flex items-center gap-2 min-w-0">
            <MobileHistoryButtons
              canGoBack={canGoBack}
              canGoForward={canGoForward}
              onBack={goBack}
              onForward={goForward}
            />
            <button
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open admin menu"
              className="hidden md:flex lg:hidden p-1.5 -ml-1 rounded-lg text-slate-700 hover:bg-slate-100 border border-slate-200 bg-white items-center justify-center cursor-pointer"
            >
              <Menu size={17} />
            </button>
            <div className="flex sm:hidden items-center gap-2 min-w-0">
              <EasyCourtsLogo size={24} className="shrink-0" />
              <span className="font-bold text-xs text-slate-900 truncate">
                {getAdminBreadcrumb()}
              </span>
            </div>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-500">
              <span className="text-slate-400">Admin Portal</span>
              <ChevronRight size={13} className="text-slate-300" />
              <span className="text-slate-400">Karnataka Judiciary</span>
              <ChevronRight size={13} className="text-slate-300" />
              <span className="font-semibold text-slate-800">{getAdminBreadcrumb()}</span>
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 flex-wrap">
            <a
              href="/"
              target="_blank"
              rel="noreferrer"
              className="text-[11px] sm:text-xs text-blue-700 bg-blue-50 hover:bg-blue-100 font-semibold px-2 sm:px-2.5 py-1 rounded-lg border border-blue-200 transition-colors flex items-center gap-1.5 no-underline"
            >
              <ExternalLink size={13} />
              <span className="hidden sm:inline">Open Public Cause List</span>
              <span className="sm:hidden">Public</span>
            </a>

            <button
              onClick={() => setAuditLogOpen(true)}
              className="text-[11px] sm:text-xs text-slate-600 hover:text-slate-900 font-medium px-2 sm:px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 transition-colors flex items-center gap-1.5"
            >
              <History size={13} />
              <span className="hidden sm:inline">View audit log</span>
              <span className="sm:hidden">Logs</span>
            </button>

            {authRequired && (
              <button
                onClick={handleAdminSignOut}
                className="text-[11px] sm:text-xs text-rose-700 bg-rose-50 hover:bg-rose-100 font-medium px-2 sm:px-2.5 py-1 rounded-lg border border-rose-200 transition-colors flex items-center gap-1.5"
              >
                <LogOut size={13} />
                <span>Sign Out</span>
              </button>
            )}
          </div>
        </header>

        <main className="p-3.5 sm:p-6 pb-20 md:pb-6 max-w-7xl w-full mx-auto flex-1">
          <Suspense
            fallback={
              <div className="py-20 flex items-center justify-center">
                <Spin size="large" />
              </div>
            }
          >
            <Dashboard
              selectedDate={selectedDate}
              onDateChange={setSelectedDate}
              latestFetch={latestFetch}
              onFetchComplete={setLatestFetch}
            />
          </Suspense>
        </main>

        <MobileBottomNav
          items={[
            {
              key: "overview",
              label: "Overview",
              icon: <LayoutDashboard size={16} />,
              active: rawTab === "overview",
              onClick: () => selectAdminTab("overview"),
            },
            {
              key: "fetch",
              label: "Fetch",
              icon: <RefreshCw size={16} />,
              active: rawTab === "fetch",
              onClick: () => selectAdminTab("fetch"),
            },
            {
              key: "errors",
              label: "Errors",
              icon: <AlertTriangle size={16} />,
              active: rawTab === "errors",
              onClick: () => selectAdminTab("errors"),
            },
            {
              key: "database",
              label: "Database",
              icon: <Database size={16} />,
              active: rawTab === "database",
              onClick: () => selectAdminTab("database"),
            },
            {
              key: "traffic",
              label: "Traffic",
              icon: <Activity size={16} />,
              active: rawTab === "traffic",
              onClick: () => selectAdminTab("traffic"),
            },
          ]}
        />
      </div>

      {/* Audit Log Modal */}
      <Modal
        open={auditLogOpen}
        onCancel={() => setAuditLogOpen(false)}
        footer={null}
        width={580}
        centered
        title={
          <div className="flex items-center gap-2 pb-1">
            <History size={16} className="text-slate-700" />
            <span className="font-semibold text-slate-900">System Extraction Audit Log</span>
          </div>
        }
      >
        <div className="space-y-3 pt-2 text-xs">
          <div className="bg-slate-50 rounded-xl p-3 border border-slate-200/70">
            <div className="flex items-center justify-between text-slate-500 mb-1">
              <span className="font-medium text-slate-800">Current Hearing Date Collection</span>
              <span>{selectedDate}</span>
            </div>
            <div className="text-slate-600">
              {latestFetch ? (
                <span>
                  Extracted <strong>{latestFetch.records_extracted}</strong> cases from{" "}
                  <strong>{latestFetch.total_channels_checked}</strong> channel feeds.
                </span>
              ) : (
                <span className="text-slate-400 italic">
                  No extraction performed in this active session.
                </span>
              )}
            </div>
          </div>

          <div className="border border-slate-200/70 rounded-xl p-3 space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Recent PostgreSQL Audit Events
            </div>
            {auditLoading ? (
              <div className="py-4 text-center text-slate-400">Loading audit events...</div>
            ) : auditAuthError ? (
              <div className="py-3 text-slate-500">
                Sign in via the Admin Portal form to inspect persisted audit logs.
              </div>
            ) : auditLogs.length === 0 ? (
              <div className="py-3 text-slate-400 italic">No audit events logged yet.</div>
            ) : (
              <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1 text-slate-700">
                {auditLogs.map((log) => (
                  <div
                    key={log.id}
                    className="flex items-start justify-between gap-3 py-1.5 border-b border-slate-100 last:border-b-0"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <CheckCircle2 size={12} className="text-emerald-600 shrink-0" />
                        <span className="font-mono text-[10px] font-semibold uppercase text-slate-500">
                          {log.event_type}
                        </span>
                        {log.hearing_date && (
                          <span className="text-[10px] text-slate-400 font-mono">
                            ({log.hearing_date})
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-slate-800 mt-0.5 break-words">
                        {log.summary}
                      </div>
                    </div>
                    <span className="text-[10px] text-slate-400 font-mono shrink-0">
                      {log.created_at ? dayjs(log.created_at).format("MMM D HH:mm") : ""}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </Modal>
    </div>
  );
}

function AppRouter() {
  const location = useLocation();
  if (location.pathname.startsWith("/admin")) {
    return <AdminShell />;
  }
  return <PublicShell />;
}

export default function App() {
  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: "#0f172a",
          borderRadius: 8,
          colorBgContainer: "#ffffff",
          colorBorder: "#e2e8f0",
          colorText: "#0f172a",
          colorTextSecondary: "#64748b",
        },
      }}
    >
      <BrowserRouter>
        <AppRouter />
      </BrowserRouter>
    </ConfigProvider>
  );
}
