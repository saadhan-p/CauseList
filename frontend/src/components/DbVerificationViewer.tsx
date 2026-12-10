import { useEffect, useState } from "react";
import {
  Button,
  Input,
  Modal,
  Pagination,
  Popconfirm,
  Select,
  Table,
  Tag,
  Tooltip,
  message,
} from "antd";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Eye,
  FileCode,
  HardDrive,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  Table as TableIcon,
  Trash2,
} from "lucide-react";
import {
  compactDatabase,
  deleteDay,
  getDbStats,
  purgeOldDays,
  queryDbTable,
} from "../services/api";
import type { DbStatsResponse, DbTableQueryResponse } from "../types/causelist";

export function DbVerificationViewer() {
  const [stats, setStats] = useState<DbStatsResponse | null>(null);
  const [selectedTable, setSelectedTable] = useState<string>("causelist_records");
  const [loading, setLoading] = useState(false);
  const [tableData, setTableData] = useState<DbTableQueryResponse | null>(null);

  // Filters
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedDate, setSelectedDate] = useState<string | undefined>(undefined);
  const [verificationFilter, setVerificationFilter] = useState<"all" | "needs_verification" | "verified">("all");

  // Detail Modal
  const [inspectRow, setInspectRow] = useState<Record<string, any> | null>(null);
  const [keepDays, setKeepDays] = useState<number>(3);

  useEffect(() => {
    void loadStats();
  }, []);

  useEffect(() => {
    void loadTableRows();
  }, [selectedTable, page, pageSize, selectedDate, verificationFilter]);

  async function loadStats() {
    try {
      const data = await getDbStats();
      setStats(data);
    } catch {
      message.error("Failed to load PostgreSQL database statistics.");
    }
  }

  async function loadTableRows() {
    setLoading(true);
    try {
      const needsVer =
        verificationFilter === "needs_verification"
          ? true
          : verificationFilter === "verified"
          ? false
          : undefined;

      const data = await queryDbTable({
        table_name: selectedTable,
        page,
        page_size: pageSize,
        search: searchTerm || undefined,
        hearing_date: selectedDate || undefined,
        needs_verification: needsVer,
      });
      setTableData(data);
    } catch {
      message.error("Failed to query database table.");
    } finally {
      setLoading(false);
    }
  }

  function handleSearchSubmit() {
    setPage(1);
    void loadTableRows();
  }

  function handleResetFilters() {
    setSearchTerm("");
    setSelectedDate(undefined);
    setVerificationFilter("all");
    setPage(1);
  }

  async function handleCompactDb() {
    setLoading(true);
    try {
      const res = await compactDatabase();
      const kb = (res.reclaimed_bytes / 1024).toFixed(1);
      message.success(
        res.reclaimed_bytes > 0
          ? `Vacuumed ${res.dialect} DB — reclaimed ${kb} KB`
          : `Analyzed ${res.dialect} DB — statistics refreshed`
      );
      await loadStats();
      await loadTableRows();
    } catch {
      message.error("Database optimization failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleDeleteDay(hearingDate: string) {
    setLoading(true);
    try {
      const res = await deleteDay(hearingDate);
      message.success(`Deleted ${res.deleted_records} records for ${hearingDate}`);
      if (selectedDate === hearingDate) {
        setSelectedDate(undefined);
      }
      await loadStats();
      await loadTableRows();
    } catch {
      message.error(`Failed to delete ${hearingDate}`);
    } finally {
      setLoading(false);
    }
  }

  async function handlePurgeOldDays() {
    setLoading(true);
    try {
      const res = await purgeOldDays(keepDays);
      if (res.deleted_dates.length === 0 && res.deleted_records === 0) {
        message.info(`No days older than ${keepDays} days (cutoff: ${res.cutoff_date})`);
      } else {
        message.success(
          `Purged ${res.deleted_dates.length} day(s) and ${res.deleted_records} records`
        );
        await loadStats();
        await loadTableRows();
      }
    } catch {
      message.error("Failed to purge old days.");
    } finally {
      setLoading(false);
    }
  }

  const tableCounts = Object.fromEntries(
    (stats?.tables || []).map((t) => [t.name, t.row_count])
  );

  return (
    <div className="space-y-5">
      {/* DB Overview Header Stats */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {/* DB File Info */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Database Engine
            </span>
            <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded uppercase">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>{" "}
              {stats?.dialect || "postgresql"}
            </span>
          </div>
          <div className="text-base font-bold text-slate-900 truncate">
            {stats ? stats.db_filename : "causelist"}
          </div>
          <div className="text-[11px] text-slate-400 truncate mt-1">
            URL: <code className="text-slate-600 bg-slate-50 px-1 rounded">{stats?.db_path || "postgresql://localhost:5432/causelist"}</code>
          </div>
        </div>

        {/* DB Size */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Storage Size
            </span>
            <HardDrive size={15} className="text-slate-400" />
          </div>
          <div className="text-2xl font-bold text-slate-900">
            {stats ? stats.file_size_formatted : "--"}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            {stats?.file_size_bytes?.toLocaleString() || 0} bytes in app tables
            {stats?.database_total_formatted ? (
              <span className="block text-[10px] text-slate-400/90 mt-0.5">
                {stats.database_total_formatted} total DB (incl. PG system catalogs)
              </span>
            ) : null}
          </div>
        </div>

        {/* Total Records */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Total Parsed Records
            </span>
            <Database size={15} className="text-slate-400" />
          </div>
          <div className="text-2xl font-bold text-blue-600">
            {stats ? stats.total_records.toLocaleString() : "--"}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            In table <code className="text-slate-600 font-mono">causelist_records</code>
          </div>
        </div>

        {/* Stored Days */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Collection Runs
            </span>
            <TableIcon size={15} className="text-slate-400" />
          </div>
          <div className="text-2xl font-bold text-slate-900">
            {stats ? stats.total_collections : "--"}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            Across {stats?.dates.length || 0} unique hearing dates
          </div>
        </div>
      </div>

      {/* Action Toolbar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs space-y-3.5 min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex items-center gap-2">
            <TableIcon size={14} className="text-slate-500" />
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Inspect Table
            </span>
          </div>

          {/* Action buttons: Refresh, Vacuum / Analyze, and Purge */}
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="small"
              icon={<RefreshCw size={13} className={loading ? "animate-spin" : ""} />}
              onClick={() => {
                void loadStats();
                void loadTableRows();
              }}
              className="text-xs"
            >
              Refresh
            </Button>
            <Button
              size="small"
              icon={<Sparkles size={13} />}
              onClick={handleCompactDb}
              className="text-xs font-medium text-slate-700"
            >
              Vacuum / Analyze
            </Button>
            <Popconfirm
              title={`Purge days older than ${keepDays} days?`}
              description={
                <div className="space-y-2 pt-1">
                  <div className="text-xs text-slate-500">
                    Deletes stored collections and case records older than the retention window.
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
              okText="Purge"
              okButtonProps={{ danger: true }}
            >
              <Button
                size="small"
                danger
                icon={<Trash2 size={13} />}
                className="text-xs font-medium"
              >
                Purge &gt;{keepDays}d
              </Button>
            </Popconfirm>
          </div>
        </div>

        {/* Clean Wrapping Table Switcher Pills */}
        <div className="flex flex-wrap items-center gap-1.5 bg-slate-100/80 p-1.5 rounded-xl border border-slate-200/70">
          {[
            { key: "causelist_records", label: "causelist_records" },
            { key: "daily_collections", label: "daily_collections" },
            { key: "channels", label: "channels" },
            { key: "ingestion_runs", label: "ingestion_runs" },
            { key: "audit_logs", label: "audit_logs" },
          ].map((tbl) => {
            const active = selectedTable === tbl.key;
            const count = tableCounts[tbl.key] ?? 0;
            return (
              <button
                key={tbl.key}
                type="button"
                onClick={() => {
                  setSelectedTable(tbl.key);
                  setPage(1);
                }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer border ${
                  active
                    ? "bg-slate-900 text-white border-slate-900 shadow-xs"
                    : "bg-white/90 text-slate-600 border-slate-200/70 hover:bg-white hover:text-slate-900"
                }`}
              >
                <span className="font-mono text-[11px]">{tbl.label}</span>
                <span
                  className={`px-1.5 py-0.5 rounded-full text-[10px] font-mono leading-none ${
                    active
                      ? "bg-white/20 text-white"
                      : "bg-slate-100 text-slate-500"
                  }`}
                >
                  {count.toLocaleString()}
                </span>
              </button>
            );
          })}
        </div>

        {/* Filters Bar for causelist_records */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 pt-3 border-t border-slate-100">
          <div className="lg:col-span-4">
            <Input
              prefix={<Search size={13} className="text-slate-400 mr-1" />}
              placeholder="Search case no, advocate, court, judge, party..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              onPressEnter={handleSearchSubmit}
              allowClear
              size="small"
              className="text-xs"
            />
          </div>

          <div className="lg:col-span-3">
            <Select
              className="w-full text-xs"
              size="small"
              placeholder="Filter by Hearing Date"
              value={selectedDate}
              onChange={(val) => {
                setSelectedDate(val);
                setPage(1);
              }}
              allowClear
              options={(stats?.dates || []).map((d) => ({
                label: `${d.hearing_date} (${d.record_count} cases)`,
                value: d.hearing_date,
              }))}
            />
          </div>

          {selectedTable === "causelist_records" && (
            <div className="lg:col-span-3">
              <Select
                className="w-full text-xs"
                size="small"
                value={verificationFilter}
                onChange={(val) => {
                  setVerificationFilter(val);
                  setPage(1);
                }}
                options={[
                  { label: "All Verification States", value: "all" },
                  { label: "Needs Verification Only (Flagged)", value: "needs_verification" },
                  { label: "Verified / Clean Only", value: "verified" },
                ]}
              />
            </div>
          )}

          <div className="lg:col-span-2 flex items-center gap-2">
            <Button
              size="small"
              type="primary"
              className="bg-slate-900 text-white text-xs flex-1"
              onClick={handleSearchSubmit}
            >
              Filter
            </Button>
            {(searchTerm || selectedDate || verificationFilter !== "all") && (
              <Button size="small" onClick={handleResetFilters} className="text-xs text-slate-500">
                Clear
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Table Data View */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between text-xs text-slate-500">
          <div>
            Showing rows from <code className="font-mono text-slate-800 font-semibold">{selectedTable}</code>
          </div>
          <div>
            Total Matching: <strong className="text-slate-800">{tableData?.total || 0}</strong> rows
          </div>
        </div>

        {selectedTable === "causelist_records" ? (
          <Table
            rowKey="id"
            size="small"
            loading={loading}
            dataSource={tableData?.rows || []}
            pagination={false}
            scroll={{ x: 1050 }}
            onRow={(row) => ({
              onClick: () => setInspectRow(row),
              className: "cursor-pointer hover:bg-slate-50/80 transition-colors",
            })}
            columns={[
              {
                title: "ID",
                dataIndex: "id",
                width: 65,
                render: (v) => <span className="text-xs text-slate-400 font-mono">#{v}</span>,
              },
              {
                title: "Date",
                dataIndex: "hearing_date",
                width: 100,
                render: (v) => <span className="text-xs font-medium text-slate-700">{v}</span>,
              },
              {
                title: "Case Number",
                dataIndex: "case_number",
                width: 150,
                render: (v, r) => (
                  <div className="flex items-center gap-1.5">
                    <span className="font-semibold text-xs text-slate-900">{v || "Unnumbered"}</span>
                    {r.needs_verification === 1 && (
                      <Tooltip title={`Flagged: ${r.verification_reason || "Check data"}`}>
                        <AlertTriangle size={13} className="text-amber-500 shrink-0" />
                      </Tooltip>
                    )}
                  </div>
                ),
              },
              {
                title: "Advocate",
                dataIndex: "lawyer_name",
                width: 140,
                render: (v) => <span className="text-xs text-slate-800 font-medium">{v || "-"}</span>,
              },
              {
                title: "Court Hall",
                dataIndex: "court_hall",
                width: 100,
                render: (v) => <Tag className="text-[11px] font-mono">{v || "-"}</Tag>,
              },
              {
                title: "District & Court",
                dataIndex: "district",
                render: (_, r) => (
                  <div className="text-xs text-slate-600 truncate max-w-[200px]">
                    <span className="font-medium text-slate-800">{r.district}</span>
                    {r.court_name && <span className="text-slate-400"> • {r.court_name}</span>}
                  </div>
                ),
              },
              {
                title: "Stage",
                dataIndex: "case_stage",
                width: 110,
                render: (v) => <span className="text-xs text-slate-500 truncate block">{v || "-"}</span>,
              },
              {
                title: "Channel Origin",
                dataIndex: "telegram_channel",
                width: 130,
                render: (v) => <span className="text-[11px] text-slate-400 truncate block font-mono">{v}</span>,
              },
              {
                title: "Action",
                width: 95,
                render: (_, r) => (
                  <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                    <Button
                      size="small"
                      type="text"
                      icon={<Eye size={13} className="text-slate-400" />}
                      onClick={() => setInspectRow(r)}
                    />
                    <Popconfirm
                      title={`Delete ${r.hearing_date}?`}
                      description="Removes all cases and collection runs for this date."
                      onConfirm={() => handleDeleteDay(r.hearing_date)}
                      okText="Delete"
                      okButtonProps={{ danger: true }}
                    >
                      <Button
                        size="small"
                        type="text"
                        danger
                        icon={<Trash2 size={13} />}
                      />
                    </Popconfirm>
                  </div>
                ),
              },
            ]}
          />
        ) : selectedTable === "daily_collections" ? (
          <Table
            rowKey="hearing_date"
            size="small"
            loading={loading}
            dataSource={tableData?.rows || []}
            pagination={false}
            scroll={{ x: 800 }}
            onRow={(row) => ({
              onClick: () => setInspectRow(row),
              className: "cursor-pointer hover:bg-slate-50/80 transition-colors",
            })}
            columns={[
              {
                title: "Hearing Date",
                dataIndex: "hearing_date",
                width: 120,
                render: (v) => <span className="text-xs font-bold text-slate-900">{v}</span>,
              },
              {
                title: "Complete",
                dataIndex: "is_complete",
                width: 90,
                render: (v) =>
                  v === 1 ? (
                    <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded font-medium">
                      <CheckCircle2 size={12} /> Yes
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[11px] text-rose-700 bg-rose-50 px-2 py-0.5 rounded font-medium">
                      <ShieldAlert size={12} /> Partial
                    </span>
                  ),
              },
              {
                title: "Demo Mode",
                dataIndex: "is_demo_data",
                width: 90,
                render: (v) =>
                  v === 1 ? (
                    <Tag color="orange" className="text-[10px]">Demo</Tag>
                  ) : (
                    <Tag color="green" className="text-[10px]">Real Feeds</Tag>
                  ),
              },
              {
                title: "Channels (Checked / OK / Failed)",
                render: (_, r) => (
                  <span className="text-xs text-slate-700">
                    <strong>{r.total_channels_checked}</strong> total •{" "}
                    <span className="text-emerald-700">{r.successful_channels} ok</span> •{" "}
                    <span className="text-rose-700">{r.failed_channels} failed</span>
                  </span>
                ),
              },
              {
                title: "Docs Downloaded",
                dataIndex: "documents_downloaded",
                width: 130,
                render: (v) => <span className="text-xs font-semibold text-slate-800">{v} files</span>,
              },
              {
                title: "Updated At",
                dataIndex: "updated_at",
                width: 160,
                render: (v) => <span className="text-xs text-slate-400 font-mono">{v}</span>,
              },
              {
                title: "Action",
                width: 95,
                render: (_, r) => (
                  <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                    <Button
                      size="small"
                      type="text"
                      icon={<Eye size={13} className="text-slate-400" />}
                      onClick={() => setInspectRow(r)}
                    />
                    <Popconfirm
                      title={`Delete ${r.hearing_date}?`}
                      description="Removes all cases and collection runs for this date."
                      onConfirm={() => handleDeleteDay(r.hearing_date)}
                      okText="Delete"
                      okButtonProps={{ danger: true }}
                    >
                      <Button
                        size="small"
                        type="text"
                        danger
                        icon={<Trash2 size={13} />}
                      />
                    </Popconfirm>
                  </div>
                ),
              },
            ]}
          />
        ) : (
          <Table
            rowKey={(r) => String(r.id ?? r.hearing_date ?? JSON.stringify(r))}
            size="small"
            loading={loading}
            dataSource={tableData?.rows || []}
            pagination={false}
            scroll={{ x: 900 }}
            onRow={(row) => ({
              onClick: () => setInspectRow(row),
              className: "cursor-pointer hover:bg-slate-50/80 transition-colors",
            })}
            columns={[
              ...(tableData?.columns || [])
                .filter((col) => !col.endsWith("_json"))
                .slice(0, 7)
                .map((col) => ({
                  title: col,
                  dataIndex: col,
                  render: (v: unknown) => (
                    <span className="text-xs text-slate-700 truncate block max-w-[200px]">
                      {v === null || v === undefined ? "-" : String(v)}
                    </span>
                  ),
                })),
              {
                title: "Action",
                width: 70,
                render: (_: unknown, r: Record<string, any>) => (
                  <Button
                    size="small"
                    type="text"
                    icon={<Eye size={13} className="text-slate-400" />}
                    onClick={(e) => {
                      e.stopPropagation();
                      setInspectRow(r);
                    }}
                  />
                ),
              },
            ]}
          />
        )}

        {/* Pagination */}
        <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
          <span className="text-xs text-slate-400">
            Page {page} of {Math.max(1, Math.ceil((tableData?.total || 0) / pageSize))}
          </span>
          <Pagination
            size="small"
            current={page}
            pageSize={pageSize}
            total={tableData?.total || 0}
            showSizeChanger
            pageSizeOptions={["15", "25", "50", "100"]}
            onChange={(newPage, newPageSize) => {
              setPage(newPage);
              setPageSize(newPageSize);
            }}
          />
        </div>
      </div>

      {/* Row Raw Data Inspector Modal */}
      <Modal
        open={Boolean(inspectRow)}
        onCancel={() => setInspectRow(null)}
        footer={null}
        width={700}
        title={
          <div className="flex items-center gap-2">
            <FileCode size={16} className="text-slate-700" />
            <span className="font-semibold text-sm text-slate-900">
              Raw Record Inspector ({selectedTable})
            </span>
          </div>
        }
      >
        {inspectRow && (
          <div className="space-y-4 pt-2 text-xs">
            <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-3.5 space-y-2">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-1">
                Primary Attributes
              </div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-slate-700">
                {Object.entries(inspectRow)
                  .filter(([k]) => !k.endsWith("_json"))
                  .map(([key, value]) => (
                    <div key={key} className="flex flex-col border-b border-slate-200/40 pb-1">
                      <span className="text-[10px] text-slate-400 uppercase font-mono">{key}</span>
                      <span className="font-medium text-slate-900 break-words">
                        {value === null || value === undefined
                          ? "-"
                          : typeof value === "boolean"
                          ? String(value)
                          : String(value)}
                      </span>
                    </div>
                  ))}
              </div>
            </div>

            {/* If JSON columns exist, render formatted */}
            {Object.entries(inspectRow)
              .filter(([k]) => k.endsWith("_json"))
              .map(([key, value]) => {
                let formatted = "";
                try {
                  formatted = JSON.stringify(JSON.parse(value), null, 2);
                } catch {
                  formatted = String(value);
                }
                return (
                  <div key={key} className="border border-slate-200/80 rounded-xl p-3 bg-slate-900 text-slate-200 space-y-1">
                    <div className="text-[10px] font-mono text-slate-400 uppercase font-bold">
                      {key}
                    </div>
                    <pre className="text-[11px] font-mono overflow-x-auto max-h-48 text-emerald-400 m-0">
                      {formatted}
                    </pre>
                  </div>
                );
              })}
          </div>
        )}
      </Modal>
    </div>
  );
}
