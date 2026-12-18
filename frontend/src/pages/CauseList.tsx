import { useEffect, useMemo, useRef, useState } from "react";
import {
  Button,
  DatePicker,
  Drawer,
  Input,
  Pagination,
  Select,
  Spin,
  Table,
  message,
} from "antd";
import dayjs from "dayjs";
import {
  ChevronRight,
  ListFilter,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { CaseDetailModal } from "../components/CaseDetailModal";
import { ChannelStatusBanner } from "../components/ChannelStatusBanner";
import { LawyerCauseListModal } from "../components/LawyerCauseListModal";
import {
  getDistricts,
  getEcourtsComplexes,
  getStoredDates,
  searchCauseList,
} from "../services/api";
import type {
  CauseListRecord,
  EcourtsComplexInfo,
  FetchCauseListResponse,
} from "../types/causelist";

interface CauseListProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
  latestFetch: FetchCauseListResponse | null;
}

export function CauseList({ selectedDate, onDateChange, latestFetch }: CauseListProps) {
  const [searchParams] = useSearchParams();
  const [records, setRecords] = useState<CauseListRecord[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [complexes, setComplexes] = useState<EcourtsComplexInfo[]>([]);
  const [extraCourtNames, setExtraCourtNames] = useState<string[]>([]);
  const [storedDates, setStoredDates] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const autoSelectedDateRef = useRef(false);
  const [selectedCase, setSelectedCase] = useState<CauseListRecord | null>(null);
  const [makeListModalOpen, setMakeListModalOpen] = useState(false);
  const [mobilePage, setMobilePage] = useState(1);
  const [totalRecords, setTotalRecords] = useState(0);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  const availableLawyers = useMemo(() => {
    const set = new Set<string>();
    for (const r of records) {
      if (r.lawyer_name?.trim()) {
        for (const part of r.lawyer_name.split(/\s+\/\s+/)) {
          const clean = part.trim();
          if (clean) set.add(clean);
        }
      }
    }
    return Array.from(set).sort();
  }, [records]);

  const [lawyerName, setLawyerName] = useState("");
  const [courtHall, setCourtHall] = useState("");
  const [district, setDistrict] = useState<string | undefined>(undefined);
  const [courtName, setCourtName] = useState<string | undefined>(undefined);
  const [query, setQuery] = useState(searchParams.get("q") || "");

  const courtOptions = useMemo(() => {
    const opts: { label: string; value: string }[] = [];
    const seen = new Set<string>();
    for (const c of complexes) {
      const val = c.name.trim();
      if (val && !seen.has(val.toLowerCase())) {
        seen.add(val.toLowerCase());
        opts.push({ label: `${c.short_name} — ${val}`, value: val });
      }
    }
    for (const extra of extraCourtNames) {
      const val = extra.trim();
      if (val && !seen.has(val.toLowerCase())) {
        seen.add(val.toLowerCase());
        opts.push({ label: val, value: val });
      }
    }
    return opts;
  }, [complexes, extraCourtNames]);

  useEffect(() => {
    const q = searchParams.get("q");
    if (q !== null && q !== query) {
      setQuery(q);
    }
  }, [searchParams]);

  useEffect(() => {
    void getDistricts().then(setDistricts).catch(() => { });
    void getEcourtsComplexes().then(setComplexes).catch(() => { });
    void getStoredDates().then(setStoredDates).catch(() => { });
  }, []);

  useEffect(() => {
    if (
      !autoSelectedDateRef.current &&
      storedDates.length > 0 &&
      !storedDates.includes(selectedDate) &&
      records.length === 0 &&
      !loading
    ) {
      autoSelectedDateRef.current = true;
      onDateChange(storedDates[0]);
    }
  }, [storedDates, selectedDate, records.length, loading, onDateChange]);

  useEffect(() => {
    void runSearch();
  }, [selectedDate, latestFetch]);

  async function runSearch(overrides?: {
    district?: string | undefined;
    courtName?: string | undefined;
    reset?: boolean;
    page?: number;
  }) {
    setLoading(true);
    try {
      const activeLawyer = overrides?.reset ? "" : lawyerName;
      const activeHall = overrides?.reset ? "" : courtHall;
      const activeDistrict = overrides?.reset
        ? undefined
        : "district" in (overrides || {})
        ? overrides?.district
        : district;
      const activeCourt = overrides?.reset
        ? undefined
        : "courtName" in (overrides || {})
        ? overrides?.courtName
        : courtName;
      const activeQuery = overrides?.reset ? "" : query;

      const data = await searchCauseList({
        hearing_date: selectedDate,
        lawyer_name: activeLawyer || undefined,
        court_hall: activeHall || undefined,
        district: activeDistrict || undefined,
        court_name: activeCourt || undefined,
        query: activeQuery || undefined,
        page: overrides?.page || 1,
        page_size: 15,
      });
      setRecords(data.items);
      setTotalRecords(data.total);
      setMobilePage(data.page);

      // Remember any non-complex court names (e.g. Telegram/manual uploads)
      const extras = new Set<string>(extraCourtNames);
      let changed = false;
      for (const r of data.items) {
        const cn = r.court_name?.trim();
        if (cn && !extras.has(cn)) {
          extras.add(cn);
          changed = true;
        }
      }
      if (changed) {
        setExtraCourtNames(Array.from(extras).sort());
      }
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
    setCourtName(undefined);
    setQuery("");
    void runSearch({ reset: true });
  }

  const hasFilters = Boolean(
    lawyerName || courtHall || district || courtName || query
  );

  return (
    <div className="space-y-5">
      {/* Title & Actions Bar */}
      <div className="hidden md:flex md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 m-0">
            Cause List Case Roster
          </h1>
          <p className="text-xs text-slate-500 mt-1 mb-0">
            Search, filter, and review indexed court cases across Karnataka judicial halls.
          </p>
        </div>
        <div className="flex items-center gap-2 w-full sm:w-auto">
          <Button
            type="primary"
            icon={<ListFilter size={14} />}
            onClick={() => setMakeListModalOpen(true)}
            className="w-full sm:w-auto bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold h-[36px] sm:h-[32px] px-3.5 flex items-center justify-center gap-1.5"
          >
            Make List
          </Button>
        </div>
      </div>

      <div className="hidden md:block">
        <ChannelStatusBanner data={latestFetch} publicMode />
      </div>

      <div className="md:hidden space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-lg font-bold tracking-tight text-slate-900 m-0">
              Cause List
            </h1>
            <p className="text-[11px] text-slate-500 mt-0.5 mb-0">
              {totalRecords} matching case{totalRecords === 1 ? "" : "s"}
            </p>
          </div>
          <Button
            type="primary"
            size="small"
            icon={<ListFilter size={14} />}
            onClick={() => setMakeListModalOpen(true)}
            className="bg-slate-900 text-white"
          >
            Make List
          </Button>
        </div>

        {storedDates.length > 0 && (
          <div className="flex gap-2 overflow-x-auto pb-1 -mx-1 px-1">
            {storedDates.slice(0, 7).map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => {
                  autoSelectedDateRef.current = true;
                  onDateChange(d);
                }}
                className={`shrink-0 rounded-lg px-3 py-2 text-xs border transition-colors ${
                  selectedDate === d
                    ? "bg-slate-900 text-white border-slate-900 font-semibold"
                    : "bg-white text-slate-600 border-slate-200"
                }`}
              >
                {dayjs(d).format("DD MMM")}
              </button>
            ))}
          </div>
        )}

        <div className="flex gap-2">
          <Input
            prefix={<Search size={14} className="text-slate-400 mr-1" />}
            placeholder="Case, party or advocate"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onPressEnter={() => void runSearch()}
            allowClear
            size="large"
            className="flex-1"
          />
          <Button
            size="large"
            icon={<SlidersHorizontal size={16} />}
            onClick={() => setMobileFiltersOpen(true)}
            className="shrink-0"
          >
            Filters
            {hasFilters && (
              <span className="ml-1 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-slate-900 px-1 text-[9px] text-white">
                !
              </span>
            )}
          </Button>
        </div>
      </div>

      {/* Modern Filter Card */}
      <div className="hidden md:block bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-5 shadow-xs space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Hearing Date
            </label>
            <DatePicker
              className="w-full text-xs"
              format="DD-MM-YYYY"
              value={dayjs(selectedDate)}
              onChange={(d) => {
                if (d) {
                  autoSelectedDateRef.current = true;
                  onDateChange(d.format("YYYY-MM-DD"));
                }
              }}
              allowClear={false}
            />
            {storedDates.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-1.5">
                {storedDates.slice(0, 4).map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => {
                      autoSelectedDateRef.current = true;
                      onDateChange(d);
                    }}
                    className={`px-1.5 py-0.5 rounded text-[10px] font-mono border cursor-pointer transition-colors ${
                      selectedDate === d
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    {dayjs(d).format("DD-MM-YYYY")}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Lawyer / Advocate
            </label>
            <Input
              placeholder="e.g. Manjunath"
              value={lawyerName}
              onChange={(e) => setLawyerName(e.target.value)}
              onPressEnter={() => void runSearch()}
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
              onPressEnter={() => void runSearch()}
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
              onChange={(v) => {
                setDistrict(v);
                void runSearch({ district: v });
              }}
              allowClear
              showSearch
              options={districts.map((d) => ({ label: d, value: d }))}
            />
          </div>

          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Court Name
            </label>
            <Select
              className="w-full text-xs"
              placeholder="All Courts (CMM, Small Causes...)"
              value={courtName}
              onChange={(v) => {
                setCourtName(v);
                void runSearch({ courtName: v });
              }}
              allowClear
              showSearch
              optionFilterProp="label"
              options={courtOptions}
            />
          </div>

          <div className="flex items-end gap-2">
            <Button
              type="primary"
              className="w-full bg-slate-900 hover:bg-slate-800 text-white text-xs h-[32px]"
              icon={<Search size={14} />}
              onClick={() => void runSearch()}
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
        <div className="pt-2 border-t border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
          <Input
            prefix={<Search size={14} className="text-slate-400 mr-1" />}
            placeholder="Search by case number, petitioner, respondent, or judge..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onPressEnter={() => void runSearch()}
            allowClear
            className="w-full sm:max-w-md text-xs"
          />

          <span className="text-xs text-slate-400">
            Showing <strong className="text-slate-700">{totalRecords}</strong> matching cases
          </span>
        </div>
      </div>

      {/* Cases Roster: Mobile Cards (< md) + Desktop Table (>= md) */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-5 shadow-xs">
        <div className="md:hidden">
          {loading ? (
            <div className="py-12 flex items-center justify-center">
              <Spin />
            </div>
          ) : records.length === 0 ? (
            <div className="py-10 text-center space-y-3">
              <div className="w-10 h-10 rounded-full bg-slate-100 text-slate-400 mx-auto flex items-center justify-center">
                <Search size={18} />
              </div>
              <div className="text-sm font-semibold text-slate-800">No cause list cases found</div>
              <p className="text-xs text-slate-500 max-w-md mx-auto">
                No records match your active search or filters for{" "}
                <span className="font-semibold text-slate-700">{selectedDate}</span>.
              </p>
              {hasFilters && (
                <Button size="small" onClick={handleReset}>
                  Clear Filters
                </Button>
              )}
            </div>
          ) : (
            <div className="space-y-2.5">
              {records.map((rec, idx) => (
                <button
                  key={`${rec.case_number}_${rec.court_hall}_${idx}`}
                  type="button"
                  onClick={() => setSelectedCase(rec)}
                  className="w-full text-left rounded-xl border border-slate-200/80 bg-slate-50/40 hover:bg-slate-50 p-3 space-y-1.5 transition-colors"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="font-bold text-xs text-slate-900 truncate">
                        {rec.case_number || "Unnumbered"}
                      </span>
                      {rec.needs_verification && (
                        <span
                          className="w-2 h-2 rounded-full bg-amber-400 shrink-0"
                          title="Verification Required"
                        />
                      )}
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {rec.court_hall && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-slate-200/70 text-slate-800">
                          {rec.court_hall}
                        </span>
                      )}
                      {rec.case_stage && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-blue-50 text-blue-700 border border-blue-100">
                          {rec.case_stage}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="text-xs text-slate-800 font-medium leading-snug">
                    {rec.petitioner || "-"} <span className="text-slate-400 font-normal">vs</span>{" "}
                    {rec.respondent || "-"}
                  </div>

                  <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500 pt-0.5">
                    <span className="truncate font-medium text-slate-700">
                      {rec.lawyer_name || "Advocate not listed"}
                    </span>
                    <ChevronRight size={13} className="text-slate-400 shrink-0" />
                  </div>
                </button>
              ))}

              {totalRecords > 15 && (
                <div className="pt-2 flex justify-center">
                  <Pagination
                    simple
                    size="small"
                    current={mobilePage}
                    pageSize={15}
                    total={totalRecords}
                    onChange={(p) => void runSearch({ page: p })}
                  />
                </div>
              )}
            </div>
          )}
        </div>

        <div className="hidden md:block">
        <Table
          rowKey={(r) => `${r.case_number}_${r.court_hall}_${r.source_message_id}`}
          loading={loading}
          dataSource={records}
          locale={{
            emptyText: (
              <div className="py-12 text-center space-y-3">
                <div className="w-10 h-10 rounded-full bg-slate-100 text-slate-400 mx-auto flex items-center justify-center">
                  <Search size={18} />
                </div>
                <div className="text-sm font-semibold text-slate-800">No cause list cases found</div>
                <p className="text-xs text-slate-500 max-w-md mx-auto">
                  No records match your active search or filters for{" "}
                  <span className="font-semibold text-slate-700">{selectedDate}</span>.
                  Try selecting another hearing date or clearing your active search filters.
                </p>
                {hasFilters && (
                  <div className="pt-2 flex items-center justify-center gap-2">
                    <Button size="small" onClick={handleReset}>
                      Clear Filters
                    </Button>
                  </div>
                )}
              </div>
            ),
          }}
          pagination={{
            current: mobilePage,
            pageSize: 15,
            total: totalRecords,
            onChange: (page) => void runSearch({ page }),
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
              width: 150,
              sorter: (a, b) => (a.case_stage || "").localeCompare(b.case_stage || ""),
              render: (v) =>
                v ? (
                  <span className="inline-flex items-center whitespace-nowrap px-2 py-0.5 rounded-md text-[11px] font-medium bg-blue-50 text-blue-700 border border-blue-100 max-w-[180px] truncate">
                    {v}
                  </span>
                ) : (
                  <span className="text-slate-400">-</span>
                ),
            },
            {
              title: "",
              align: "right",
              width: 44,
              render: () => (
                <div className="flex items-center justify-end text-xs text-slate-400">
                  <ChevronRight size={14} className="text-slate-300 group-hover:text-slate-600 transition-colors" />
                </div>
              ),
            },
          ]}
        />
        </div>
      </div>

      <Drawer
        title="Filter cases"
        placement="bottom"
        open={mobileFiltersOpen}
        onClose={() => setMobileFiltersOpen(false)}
        height="min(680px, calc(100dvh - 56px))"
        styles={{ header: { borderBottom: "1px solid #f1f5f9" }, body: { padding: 16 } }}
      >
        <div className="space-y-4">
          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Lawyer / Advocate
            </label>
            <Input
              placeholder="Lawyer name"
              value={lawyerName}
              onChange={(e) => setLawyerName(e.target.value)}
              allowClear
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
              allowClear
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              District
            </label>
            <Select
              className="w-full"
              placeholder="All Districts"
              value={district}
              onChange={setDistrict}
              allowClear
              showSearch
              options={districts.map((d) => ({ label: d, value: d }))}
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-1">
              Court
            </label>
            <Select
              className="w-full"
              placeholder="All Courts"
              value={courtName}
              onChange={setCourtName}
              allowClear
              showSearch
              optionFilterProp="label"
              options={courtOptions}
            />
          </div>
          <div className="flex gap-2 pt-2">
            {hasFilters && (
              <Button
                className="flex-1"
                onClick={() => {
                  handleReset();
                  setMobileFiltersOpen(false);
                }}
              >
                Clear
              </Button>
            )}
            <Button
              type="primary"
              className="flex-1 bg-slate-900"
              icon={<Search size={14} />}
              onClick={() => {
                void runSearch();
                setMobileFiltersOpen(false);
              }}
            >
              Apply Filters
            </Button>
          </div>
        </div>
      </Drawer>

      <CaseDetailModal record={selectedCase} onClose={() => setSelectedCase(null)} />
      <LawyerCauseListModal
        open={makeListModalOpen}
        onClose={() => setMakeListModalOpen(false)}
        initialLawyerName={lawyerName}
        initialDate={selectedDate}
        availableLawyers={availableLawyers}
      />
    </div>
  );
}
