import { useEffect, useState } from "react";
import {
  Button,
  DatePicker,
  Input,
  Select,
  Table,
  message,
} from "antd";
import dayjs from "dayjs";
import {
  Download,
  FileSpreadsheet,
  Search,
  X,
  ChevronRight,
} from "lucide-react";
import { CaseDetailModal } from "../components/CaseDetailModal";
import { ChannelStatusBanner } from "../components/ChannelStatusBanner";
import { exportFile, getDistricts, searchCauseList } from "../services/api";
import type { CauseListRecord, FetchCauseListResponse } from "../types/causelist";

interface CauseListProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
  latestFetch: FetchCauseListResponse | null;
}

export function CauseList({ selectedDate, onDateChange, latestFetch }: CauseListProps) {
  const [records, setRecords] = useState<CauseListRecord[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState<"pdf" | "excel" | null>(null);
  const [selectedCase, setSelectedCase] = useState<CauseListRecord | null>(null);

  const [lawyerName, setLawyerName] = useState("");
  const [courtHall, setCourtHall] = useState("");
  const [district, setDistrict] = useState<string | undefined>(undefined);
  const [courtName, setCourtName] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    void getDistricts().then(setDistricts).catch(() => { });
  }, []);

  useEffect(() => {
    void runSearch();
  }, [selectedDate, latestFetch]);

  async function runSearch() {
    setLoading(true);
    try {
      const data = await searchCauseList({
        hearing_date: selectedDate,
        lawyer_name: lawyerName || undefined,
        court_hall: courtHall || undefined,
        district: district || undefined,
        court_name: courtName || undefined,
        query: query || undefined,
      });
      setRecords(data);
    } catch {
      message.error("Failed to search cause list records");
    } finally {
      setLoading(false);
    }
  }

  function handleReset() {
    setLawyerName("");
    setCourtHall("");
    setDistrict(undefined);
    setCourtName("");
    setQuery("");
  }

  async function handleExport(format: "pdf" | "excel") {
    setExporting(format);
    try {
      await exportFile(format, {
        hearing_date: selectedDate,
        lawyer_name: lawyerName || undefined,
        court_hall: courtHall || undefined,
        district: district || undefined,
        court_name: courtName || undefined,
        query: query || undefined,
      });
      message.success(`Generated ${format.toUpperCase()} export`);
    } catch {
      message.error(`Failed to export ${format.toUpperCase()}`);
    } finally {
      setExporting(null);
    }
  }

  const hasFilters = Boolean(
    lawyerName || courtHall || district || courtName || query
  );

  return (
    <div className="space-y-5">
      {/* Title & Actions Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 m-0">
            Cause List Case Roster
          </h1>
          <p className="text-xs text-slate-500 mt-1 mb-0">
            Search, filter, and review indexed court cases across Karnataka judicial halls.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            icon={<Download size={14} />}
            loading={exporting === "pdf"}
            onClick={() => handleExport("pdf")}
            disabled={records.length === 0}
            className="text-xs font-medium"
          >
            Export PDF
          </Button>
          <Button
            icon={<FileSpreadsheet size={14} />}
            loading={exporting === "excel"}
            onClick={() => handleExport("excel")}
            disabled={records.length === 0}
            className="text-xs font-medium"
          >
            Export Excel
          </Button>
        </div>
      </div>

      <ChannelStatusBanner data={latestFetch} />

      {/* Modern Filter Card */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Hearing Date
            </label>
            <DatePicker
              className="w-full text-xs"
              value={dayjs(selectedDate)}
              onChange={(d) => d && onDateChange(d.format("YYYY-MM-DD"))}
              allowClear={false}
            />
          </div>

          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Lawyer / Advocate
            </label>
            <Input
              placeholder="e.g. Manjunath"
              value={lawyerName}
              onChange={(e) => setLawyerName(e.target.value)}
              onPressEnter={runSearch}
              allowClear
              className="text-xs"
            />
          </div>

          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Court Hall
            </label>
            <Input
              placeholder="e.g. SCCH12"
              value={courtHall}
              onChange={(e) => setCourtHall(e.target.value)}
              onPressEnter={runSearch}
              allowClear
              className="text-xs"
            />
          </div>

          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              District
            </label>
            <Select
              className="w-full text-xs"
              placeholder="All Districts"
              value={district}
              onChange={(v) => setDistrict(v)}
              allowClear
              showSearch
              options={districts.map((d) => ({ label: d, value: d }))}
            />
          </div>

          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Court Name
            </label>
            <Input
              placeholder="e.g. Small Causes"
              value={courtName}
              onChange={(e) => setCourtName(e.target.value)}
              onPressEnter={runSearch}
              allowClear
              className="text-xs"
            />
          </div>

          <div className="flex items-end gap-2">
            <Button
              type="primary"
              className="w-full bg-slate-900 hover:bg-slate-800 text-white text-xs h-[32px]"
              icon={<Search size={14} />}
              onClick={runSearch}
            >
              Filter
            </Button>
            {hasFilters && (
              <Button
                className="h-[32px] px-2.5 text-slate-500 hover:text-slate-800"
                onClick={handleReset}
                title="Clear filters"
              >
                <X size={14} />
              </Button>
            )}
          </div>
        </div>

        {/* Global Keyword Search */}
        <div className="pt-2 border-t border-slate-100 flex items-center justify-between gap-3">
          <Input
            prefix={<Search size={14} className="text-slate-400 mr-1" />}
            placeholder="Search by case number, petitioner, respondent, or judge name..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onPressEnter={runSearch}
            allowClear
            className="max-w-md text-xs"
          />

          <span className="text-xs text-slate-400">
            Showing <strong className="text-slate-700">{records.length}</strong> matching cases
          </span>
        </div>
      </div>

      {/* Cases Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs">
        <Table
          rowKey={(r) => `${r.case_number}_${r.court_hall}_${r.source_message_id}`}
          loading={loading}
          dataSource={records}
          pagination={{
            pageSize: 15,
            showTotal: (total, range) => (
              <span className="text-xs text-slate-400">
                {range[0]}-{range[1]} of {total} cases
              </span>
            ),
          }}
          scroll={{ x: 920 }}
          onRow={(record) => ({
            onClick: () => setSelectedCase(record),
            className: "cursor-pointer group hover:bg-slate-50 transition-colors",
          })}
          columns={[
            {
              title: "Case No.",
              dataIndex: "case_number",
              sorter: (a, b) => (a.case_number || "").localeCompare(b.case_number || ""),
              render: (v, rec) => (
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-slate-900 group-hover:text-blue-600 transition-colors">
                    {v || "Unnumbered"}
                  </span>
                  {rec.needs_verification && (
                    <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
                      Verify
                    </span>
                  )}
                </div>
              ),
            },
            {
              title: "Court Hall",
              dataIndex: "court_hall",
              sorter: (a, b) => (a.court_hall || "").localeCompare(b.court_hall || ""),
              render: (v) =>
                v ? (
                  <span className="px-2 py-0.5 rounded-md text-[11px] font-semibold bg-slate-100 text-slate-800 border border-slate-200">
                    {v}
                  </span>
                ) : (
                  <span className="text-slate-400">-</span>
                ),
            },
            {
              title: "District",
              dataIndex: "district",
              sorter: (a, b) => (a.district || "").localeCompare(b.district || ""),
              render: (v) => <span className="text-slate-700">{v || "-"}</span>,
            },
            {
              title: "Court",
              dataIndex: "court_name",
              sorter: (a, b) => (a.court_name || "").localeCompare(b.court_name || ""),
              render: (v) => <span className="text-slate-700 text-xs">{v || "-"}</span>,
            },
            {
              title: "Parties",
              render: (_, rec) =>
                rec.petitioner || rec.respondent ? (
                  <div className="text-xs text-slate-800 leading-snug">
                    <span className="font-medium">{rec.petitioner || "?"}</span>
                    <span className="text-slate-400 mx-1">vs</span>
                    <span>{rec.respondent || "?"}</span>
                  </div>
                ) : (
                  <span className="text-slate-400">-</span>
                ),
            },
            {
              title: "Advocate",
              dataIndex: "lawyer_name",
              sorter: (a, b) => (a.lawyer_name || "").localeCompare(b.lawyer_name || ""),
              render: (v) => <span className="font-medium text-slate-800">{v || "-"}</span>,
            },
            {
              title: "Stage",
              dataIndex: "case_stage",
              sorter: (a, b) => (a.case_stage || "").localeCompare(b.case_stage || ""),
              render: (v) =>
                v ? (
                  <span className="px-2 py-0.5 rounded-md text-[11px] font-medium bg-blue-50 text-blue-700 border border-blue-100">
                    {v}
                  </span>
                ) : (
                  <span className="text-slate-400">-</span>
                ),
            },
            {
              title: "Source",
              align: "right",
              render: (_, rec) => (
                <div className="flex items-center justify-end gap-1.5 text-xs text-slate-500">
                  <span className="truncate max-w-[120px] text-[11px] text-slate-600">
                    {rec.telegram_channel}
                  </span>
                  {rec.source_references && rec.source_references.length > 1 && (
                    <span className="text-[10px] px-1 rounded bg-purple-50 text-purple-700 border border-purple-200">
                      +{rec.source_references.length - 1}
                    </span>
                  )}
                  <ChevronRight size={13} className="text-slate-300 group-hover:text-slate-600 transition-colors" />
                </div>
              ),
            },
          ]}
        />
      </div>

      <CaseDetailModal record={selectedCase} onClose={() => setSelectedCase(null)} />
    </div>
  );
}
