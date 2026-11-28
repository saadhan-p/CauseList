import { useEffect, useState } from "react";
import {
  Button,
  DatePicker,
  Form,
  Input,
  Modal,
  Select,
  Table,
  Upload,
  message,
} from "antd";
import dayjs from "dayjs";
import {
  Calendar,
  Check,
  Database,
  ListFilter,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Table as TableIcon,
  Trash2,
  Upload as UploadIcon,
} from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { ChannelStatusBanner } from "../components/ChannelStatusBanner";
import { DbVerificationViewer } from "../components/DbVerificationViewer";
import {
  addChannel,
  deleteChannel,
  fetchCauseList,
  getChannels,
  getDistricts,
  getStoredCollection,
  getStoredDates,
  uploadCauseListFile,
} from "../services/api";
import type {
  ChannelAccessType,
  ChannelConfig,
  ChannelResult,
  FetchCauseListResponse,
} from "../types/causelist";

interface DashboardProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
  latestFetch: FetchCauseListResponse | null;
  onFetchComplete: (res: FetchCauseListResponse) => void;
}

export function Dashboard({
  selectedDate,
  onDateChange,
  latestFetch,
  onFetchComplete,
}: DashboardProps) {
  const location = useLocation();
  const [loading, setLoading] = useState(false);
  const [channels, setChannels] = useState<ChannelConfig[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [storedDates, setStoredDates] = useState<string[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "channels" | "upload" | "database">("overview");
  const [form] = Form.useForm();

  const todayStr = dayjs().format("YYYY-MM-DD");
  const tomorrowStr = dayjs().add(1, "day").format("YYYY-MM-DD");
  const selectedPreset =
    selectedDate === todayStr ? "today" : selectedDate === tomorrowStr ? "tomorrow" : "custom";

  useEffect(() => {
    if (location.state && (location.state as { tab?: "overview" | "channels" | "upload" | "database" }).tab) {
      setActiveTab((location.state as { tab: "overview" | "channels" | "upload" | "database" }).tab);
    }
  }, [location.state]);

  useEffect(() => {
    void loadMetadata();
  }, []);

  useEffect(() => {
    void loadStoredForDate(selectedDate);
  }, [selectedDate]);

  async function loadStoredForDate(dateStr: string) {
    try {
      const existing = await getStoredCollection(dateStr);
      if (existing) {
        onFetchComplete(existing);
      }
    } catch {
      // ignore if none stored yet
    }
  }

  async function loadMetadata() {
    try {
      const [ch, dist, dates] = await Promise.all([
        getChannels(),
        getDistricts(),
        getStoredDates(),
      ]);
      setChannels(ch);
      setDistricts(dist);
      setStoredDates(dates);
    } catch {
      message.error("Failed to load channel feeds or districts.");
    }
  }

  async function handleFetch() {
    setLoading(true);
    try {
      const res = await fetchCauseList(selectedDate);
      onFetchComplete(res);
      await loadMetadata();
      message.success(`Successfully collected ${res.records_extracted} cases for ${selectedDate}`);
    } catch {
      message.error("Failed to fetch cause lists from backend.");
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
        <div className="flex items-center gap-2">
          <Link to="/">
            <Button
              icon={<ListFilter size={14} />}
              className="border-slate-200 text-slate-700 hover:text-slate-900 font-medium"
            >
              Public Cause List
            </Button>
          </Link>
          <Button
            icon={<TableIcon size={14} />}
            onClick={() => setActiveTab("database")}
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

      <ChannelStatusBanner data={latestFetch} />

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
                onClick={() => setActiveTab("overview")}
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
                onClick={() => setActiveTab("channels")}
                className={`w-full flex items-center justify-between px-3 py-2 text-xs font-medium rounded-xl transition-all ${activeTab === "channels"
                    ? "bg-slate-100/90 text-slate-900 font-semibold"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
              >
                <div className="flex items-center gap-2.5">
                  <Send size={15} className="text-slate-500" />
                  <span>Channel Feeds</span>
                </div>
                <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-slate-100 text-slate-600 font-semibold">
                  {channels.length}
                </span>
              </button>

              <button
                onClick={() => setActiveTab("upload")}
                className={`w-full flex items-center justify-between px-3 py-2 text-xs font-medium rounded-xl transition-all ${activeTab === "upload"
                    ? "bg-slate-100/90 text-slate-900 font-semibold"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
              >
                <div className="flex items-center gap-2.5">
                  <UploadIcon size={15} className="text-slate-500" />
                  <span>Manual Upload</span>
                </div>
              </button>

              <button
                onClick={() => setActiveTab("database")}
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
                  SQLite
                </span>
              </button>
            </nav>

            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400 px-3 pt-5 pb-2">
              SAVED ARCHIVES
            </div>
            <div className="px-3 pb-2 flex flex-col gap-1 max-h-48 overflow-y-auto">
              {storedDates.length === 0 ? (
                <span className="text-xs text-slate-400 italic">No saved dates yet</span>
              ) : (
                storedDates.map((d) => (
                  <button
                    key={d}
                    onClick={() => onDateChange(d)}
                    className={`flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs transition-colors ${d === selectedDate
                        ? "bg-slate-900 text-white font-medium"
                        : "text-slate-600 hover:bg-slate-100"
                      }`}
                  >
                    <span>{d}</span>
                    {d === selectedDate && <Check size={12} />}
                  </button>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Center & Right Hero Cards */}
        <div className="lg:col-span-9 space-y-5">
          {activeTab === "database" ? (
            <DbVerificationViewer />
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

            {/* Right Status Card (Reference: "Payout account" card) */}
            <div className="md:col-span-5 bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 m-0">
                    Source Feeds
                  </h3>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span> Verified
                  </span>
                </div>

                <div className="mt-3 flex items-start gap-3 bg-slate-50/80 rounded-xl p-3 border border-slate-100">
                  <div className="w-9 h-9 rounded-lg bg-sky-500 text-white flex items-center justify-center shrink-0 shadow-xs">
                    <Send size={18} />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-slate-900">
                      Telegram Judicial Broadcasts
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Karnataka High Court & Districts
                    </div>
                  </div>
                </div>

                <div className="mt-3.5 space-y-2 text-xs">
                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-400">Connected Channels</span>
                    <span className="font-semibold text-slate-800">{channels.length} Channels</span>
                  </div>
                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-400">Parsing Engine</span>
                    <span className="font-semibold text-slate-800">PDF, Excel, OCR</span>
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
                  className="text-slate-700 hover:text-slate-900 font-medium inline-flex items-center gap-1"
                >
                  <Plus size={13} /> Add channel
                </button>
                <span className="text-[11px] text-slate-400 flex items-center gap-1">
                  <ShieldCheck size={13} className="text-emerald-600" /> Encrypted SQLite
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

            {/* Quick Action Buttons */}
            <div className="pt-2 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100">
              <div className="flex items-center gap-2">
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
              </div>

              <span className="text-xs text-slate-400">
                Next automated cycle: <strong className="text-slate-600 font-medium">8:00 AM IST</strong>
              </span>
            </div>
          </div>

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
    </div>
  );
}
