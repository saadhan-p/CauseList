import { useState } from "react";
import { ConfigProvider, Input, Modal } from "antd";
import dayjs from "dayjs";
import {
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Database,
  FileText,
  History,
  LayoutDashboard,
  ListFilter,
  Scale,
  Search,
  Send,
  Settings,
  ShieldCheck,
} from "lucide-react";
import {
  BrowserRouter,
  Link,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { CauseList } from "./pages/CauseList";
import { Dashboard } from "./pages/Dashboard";
import { Reports } from "./pages/Reports";
import type { FetchCauseListResponse } from "./types/causelist";

function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const [selectedDate, setSelectedDate] = useState(dayjs().format("YYYY-MM-DD"));
  const [latestFetch, setLatestFetch] = useState<FetchCauseListResponse | null>(null);
  const [auditLogOpen, setAuditLogOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const mainNavItems = [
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
  ];

  function getBreadcrumb() {
    switch (location.pathname) {
      case "/admin":
        return "Admin Operations & Ingestion";
      case "/reports":
        return "Analytics & Reports";
      default:
        return "Cause List Roster";
    }
  }

  function handleQuickSearch(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" && searchQuery.trim()) {
      navigate(`/?q=${encodeURIComponent(searchQuery.trim())}`);
    }
  }

  return (
    <div className="min-h-screen bg-[#f5f6f8] text-slate-800 flex">
      {/* Sidebar - Matching reference image */}
      <aside className="w-60 bg-white border-r border-slate-200/80 flex flex-col justify-between shrink-0 select-none z-20">
        <div>
          {/* Brand Header */}
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <Link to="/" className="flex items-center gap-2.5 text-slate-900 no-underline">
              <div className="w-7 h-7 rounded-lg bg-slate-900 text-white flex items-center justify-center font-bold text-xs shadow-xs">
                <Scale size={15} />
              </div>
              <div className="flex flex-col">
                <span className="font-bold text-sm tracking-tight text-slate-900 leading-none">
                  CauseList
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

          {/* Nav Categories */}
          <div className="px-3 py-4 space-y-6">
            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                WORKSPACE
              </div>
              <nav className="space-y-0.5">
                {mainNavItems.map((item) => {
                  const isActive = location.pathname === item.key;
                  return (
                    <button
                      key={item.key}
                      onClick={() => navigate(item.key)}
                      className={`w-full flex items-center justify-between px-3 py-2 rounded-xl text-xs font-medium transition-all ${isActive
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
                          className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${isActive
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

            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                ADMINISTRATION & FEEDS
              </div>
              <nav className="space-y-0.5 text-xs text-slate-600">
                <button
                  onClick={() => navigate("/admin")}
                  className={`w-full flex items-center justify-between px-3 py-2 rounded-xl transition-all ${
                    location.pathname === "/admin"
                      ? "bg-slate-100 text-slate-900 font-semibold"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <LayoutDashboard size={15} className={location.pathname === "/admin" ? "text-slate-900" : "text-slate-400"} />
                    <span>Admin Operations</span>
                  </div>
                  {latestFetch && (
                    <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/60">
                      {latestFetch.records_extracted}
                    </span>
                  )}
                </button>
                <button
                  onClick={() => navigate("/admin", { state: { tab: "database" } })}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <Database size={15} className="text-slate-400" />
                    <span>Database Viewer</span>
                  </div>
                  <span className="text-[10px] text-slate-400 font-mono">SQLite</span>
                </button>
                <button
                  onClick={() => navigate("/admin", { state: { tab: "channels" } })}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <Send size={15} className="text-slate-400" />
                    <span>Telegram Feeds</span>
                  </div>
                  <span className="text-[10px] text-slate-400">4 Active</span>
                </button>
                <button
                  onClick={() => navigate("/admin", { state: { tab: "upload" } })}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <FileText size={15} className="text-slate-400" />
                    <span>Manual Ingest</span>
                  </div>
                </button>
              </nav>
            </div>

            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                SETTINGS
              </div>
              <nav className="space-y-0.5 text-xs text-slate-600">
                <button
                  onClick={() => setAuditLogOpen(true)}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors"
                >
                  <BookOpen size={15} className="text-slate-400" />
                  <span>Audit Logs</span>
                </button>
                <button
                  onClick={() => setAuditLogOpen(true)}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition-colors"
                >
                  <Settings size={15} className="text-slate-400" />
                  <span>System Preferences</span>
                </button>
              </nav>
            </div>
          </div>
        </div>

        {/* Bottom Workspace Badge (Reference: Harbor & Co. card in bottom left) */}
        <div className="p-3 m-3 bg-slate-50/80 rounded-xl border border-slate-200/70 flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-orange-100 text-orange-700 flex items-center justify-center font-bold text-xs shrink-0">
            K
          </div>
          <div className="overflow-hidden leading-tight flex-1">
            <div className="text-xs font-semibold text-slate-900 truncate">Karnataka Judiciary</div>
            <div className="text-[10px] text-slate-400 truncate">High Court & District</div>
          </div>
        </div>
      </aside>

      {/* Main Container */}
      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        {/* Top Header Bar */}
        <header className="h-14 bg-white border-b border-slate-200/80 px-6 flex items-center justify-between sticky top-0 z-10">
          {/* Breadcrumbs (Reference: Workspace > Workspace settings > Payouts) */}
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span className="text-slate-400">Workspace</span>
            <ChevronRight size={13} className="text-slate-300" />
            <span className="text-slate-400">Karnataka Judiciary</span>
            <ChevronRight size={13} className="text-slate-300" />
            <span className="font-semibold text-slate-800">{getBreadcrumb()}</span>
          </div>

          {/* Right Header: Search & Audit Log button */}
          <div className="flex items-center gap-3">
            <div className="relative">
              <Input
                prefix={<Search size={13} className="text-slate-400 mr-1" />}
                placeholder="Search..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={handleQuickSearch}
                size="small"
                className="w-48 sm:w-64 text-xs bg-slate-50 border-slate-200 rounded-lg hover:bg-white focus:bg-white transition-colors"
              />
            </div>

            {/* Admin Switcher & Audit Log button */}
            <div className="flex items-center gap-2">
              {location.pathname === "/admin" ? (
                <button
                  onClick={() => navigate("/")}
                  className="text-xs text-blue-700 bg-blue-50 hover:bg-blue-100 font-semibold px-2.5 py-1 rounded-lg border border-blue-200 transition-colors flex items-center gap-1.5"
                >
                  <ListFilter size={13} />
                  <span>Public Cause List</span>
                </button>
              ) : (
                <button
                  onClick={() => navigate("/admin")}
                  className="text-xs text-slate-700 bg-slate-50 hover:bg-slate-100 font-semibold px-2.5 py-1 rounded-lg border border-slate-200 transition-colors flex items-center gap-1.5"
                >
                  <ShieldCheck size={13} className="text-slate-700" />
                  <span>Admin Operations</span>
                </button>
              )}

              <button
                onClick={() => setAuditLogOpen(true)}
                className="text-xs text-slate-600 hover:text-slate-900 font-medium px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 transition-colors flex items-center gap-1.5"
              >
                <History size={13} />
                <span>View audit log</span>
              </button>
            </div>
          </div>
        </header>

        {/* Page Content */}
        <main className="p-6 max-w-7xl w-full mx-auto flex-1">
          <Routes>
            <Route
              path="/"
              element={
                <CauseList
                  selectedDate={selectedDate}
                  onDateChange={setSelectedDate}
                  latestFetch={latestFetch}
                />
              }
            />
            <Route
              path="/admin"
              element={
                <Dashboard
                  selectedDate={selectedDate}
                  onDateChange={setSelectedDate}
                  latestFetch={latestFetch}
                  onFetchComplete={setLatestFetch}
                />
              }
            />
            <Route path="/causelist" element={<Navigate to="/" replace />} />
            <Route
              path="/reports"
              element={<Reports selectedDate={selectedDate} onDateChange={setSelectedDate} />}
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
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
                <span className="text-slate-400 italic">No extraction performed in this active session.</span>
              )}
            </div>
          </div>

          <div className="border border-slate-200/70 rounded-xl p-3 space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Extraction Pipeline Checkpoints
            </div>
            <div className="space-y-1.5 text-slate-700">
              <div className="flex items-center justify-between py-1 border-b border-slate-100">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 size={13} className="text-emerald-600" /> Telegram Telethon MTProto Gateway
                </span>
                <span className="text-emerald-700 font-medium">Ready</span>
              </div>
              <div className="flex items-center justify-between py-1 border-b border-slate-100">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 size={13} className="text-emerald-600" /> PDF & Excel Parser Engine
                </span>
                <span className="text-emerald-700 font-medium">Active</span>
              </div>
              <div className="flex items-center justify-between py-1 border-b border-slate-100">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 size={13} className="text-emerald-600" /> Tesseract OCR Fallback
                </span>
                <span className="text-emerald-700 font-medium">Installed</span>
              </div>
              <div className="flex items-center justify-between py-1">
                <span className="flex items-center gap-1.5">
                  <ShieldCheck size={13} className="text-emerald-600" /> Deduplication & Normalization
                </span>
                <span className="text-emerald-700 font-medium">Standardized</span>
              </div>
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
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
        <AppShell />
      </BrowserRouter>
    </ConfigProvider>
  );
}
