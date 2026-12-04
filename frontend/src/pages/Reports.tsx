import { useEffect, useState } from "react";
import { DatePicker, Table, message } from "antd";
import dayjs from "dayjs";
import { Scale, User } from "lucide-react";
import { getCourtHallReport, getLawyerReport } from "../services/api";
import type { CourtHallReportItem, LawyerReportItem } from "../types/causelist";

interface ReportsProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
}

export function Reports({ selectedDate, onDateChange }: ReportsProps) {
  const [lawyerData, setLawyerData] = useState<LawyerReportItem[]>([]);
  const [hallData, setHallData] = useState<CourtHallReportItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<"lawyers" | "halls">("lawyers");

  useEffect(() => {
    void loadReports();
  }, [selectedDate]);

  async function loadReports() {
    setLoading(true);
    try {
      const [lawyers, halls] = await Promise.all([
        getLawyerReport(selectedDate),
        getCourtHallReport(selectedDate),
      ]);
      setLawyerData(lawyers);
      setHallData(halls);
    } catch {
      message.error("Failed to load grouped reports");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 m-0">
            Judicial Analytics & Breakdowns
          </h1>
          <p className="text-xs text-slate-500 mt-1 mb-0">
            Grouped breakdown of extracted court hearings by advocate and court hall.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <DatePicker
            value={dayjs(selectedDate)}
            onChange={(d) => d && onDateChange(d.format("YYYY-MM-DD"))}
            allowClear={false}
            className="text-xs"
          />
        </div>
      </div>

      {/* Tabs / Segmented switcher & Stats */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-3.5 sm:p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex flex-wrap items-center gap-1.5 p-1 bg-slate-100 rounded-xl w-full sm:w-auto">
            <button
              onClick={() => setActiveTab("lawyers")}
              className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all ${activeTab === "lawyers"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-500 hover:text-slate-800"
                }`}
            >
              <User size={14} />
              <span>Advocate Breakdown ({lawyerData.length})</span>
            </button>
            <button
              onClick={() => setActiveTab("halls")}
              className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all ${activeTab === "halls"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-500 hover:text-slate-800"
                }`}
            >
              <Scale size={14} />
              <span>Court Hall Breakdown ({hallData.length})</span>
            </button>
          </div>

          <div className="text-xs text-slate-400">
            Hearing Date: <strong className="text-slate-700 font-medium">{selectedDate}</strong>
          </div>
        </div>

        {activeTab === "lawyers" ? (
          <Table
            rowKey="lawyer_name"
            loading={loading}
            dataSource={lawyerData}
            scroll={{ x: "max-content" }}
            pagination={{ pageSize: 12 }}
            expandable={{
              expandedRowRender: (item) => (
                <div className="bg-slate-50/60 p-3 rounded-xl border border-slate-200/70">
                  <div className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
                    Cases listed for {item.lawyer_name}
                  </div>
                  <Table
                    size="small"
                    pagination={false}
                    rowKey={(c) => `${c.case_number}_${c.source_message_id}`}
                    dataSource={item.cases}
                    scroll={{ x: "max-content" }}
                    columns={[
                      {
                        title: "Case No.",
                        dataIndex: "case_number",
                        render: (v) => <span className="font-semibold text-slate-900">{v || "-"}</span>,
                      },
                      {
                        title: "Court Hall",
                        dataIndex: "court_hall",
                        render: (v) => (
                          <span className="px-1.5 py-0.5 rounded text-[11px] font-medium bg-slate-200/70 text-slate-800">
                            {v || "-"}
                          </span>
                        ),
                      },
                      { title: "District", dataIndex: "district" },
                      {
                        title: "Stage",
                        dataIndex: "case_stage",
                        render: (v) => (
                          <span className="px-1.5 py-0.5 rounded text-[11px] font-medium bg-blue-50 text-blue-700">
                            {v || "-"}
                          </span>
                        ),
                      },
                      {
                        title: "Parties",
                        render: (_, c) => `${c.petitioner || "?"} vs ${c.respondent || "?"}`,
                      },
                    ]}
                  />
                </div>
              ),
            }}
            columns={[
              {
                title: "Advocate Name",
                dataIndex: "lawyer_name",
                render: (v) => <span className="font-semibold text-slate-900">{v}</span>,
              },
              {
                title: "Total Cases",
                dataIndex: "total_cases",
                sorter: (a, b) => a.total_cases - b.total_cases,
                render: (v) => (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-800">
                    {v} {v === 1 ? "case" : "cases"}
                  </span>
                ),
              },
              {
                title: "Districts",
                dataIndex: "districts",
                render: (items: string[]) => (
                  <div className="flex flex-wrap gap-1">
                    {items.map((d) => (
                      <span key={d} className="px-2 py-0.5 rounded text-[11px] bg-slate-100 text-slate-700">
                        {d}
                      </span>
                    ))}
                  </div>
                ),
              },
              {
                title: "Court Halls",
                dataIndex: "court_halls",
                render: (items: string[]) => (
                  <div className="flex flex-wrap gap-1">
                    {items.map((h) => (
                      <span
                        key={h}
                        className="px-2 py-0.5 rounded text-[11px] font-medium bg-slate-100 text-slate-800 border border-slate-200/60"
                      >
                        {h}
                      </span>
                    ))}
                  </div>
                ),
              },
            ]}
          />
        ) : (
          <Table
            rowKey={(r) => `${r.district}_${r.court_hall}_${r.court_name}`}
            loading={loading}
            dataSource={hallData}
            scroll={{ x: "max-content" }}
            pagination={{ pageSize: 12 }}
            expandable={{
              expandedRowRender: (item) => (
                <div className="bg-slate-50/60 p-3 rounded-xl border border-slate-200/70">
                  <div className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
                    Cases listed in Court Hall {item.court_hall}
                  </div>
                  <Table
                    size="small"
                    pagination={false}
                    rowKey={(c) => `${c.case_number}_${c.source_message_id}`}
                    dataSource={item.cases}
                    scroll={{ x: "max-content" }}
                    columns={[
                      {
                        title: "Case No.",
                        dataIndex: "case_number",
                        render: (v) => <span className="font-semibold text-slate-900">{v || "-"}</span>,
                      },
                      { title: "Advocate", dataIndex: "lawyer_name" },
                      {
                        title: "Parties",
                        render: (_, c) => `${c.petitioner || "?"} vs ${c.respondent || "?"}`,
                      },
                      {
                        title: "Stage",
                        dataIndex: "case_stage",
                        render: (v) => (
                          <span className="px-1.5 py-0.5 rounded text-[11px] font-medium bg-blue-50 text-blue-700">
                            {v || "-"}
                          </span>
                        ),
                      },
                    ]}
                  />
                </div>
              ),
            }}
            columns={[
              {
                title: "Court Hall",
                dataIndex: "court_hall",
                render: (v) => (
                  <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-slate-100 text-slate-900 border border-slate-200">
                    {v}
                  </span>
                ),
              },
              { title: "Court Name", dataIndex: "court_name" },
              { title: "District", dataIndex: "district" },
              {
                title: "Presiding Judge",
                dataIndex: "judge_name",
                render: (v) => <span className="text-slate-600">{v || "-"}</span>,
              },
              {
                title: "Total Cases",
                dataIndex: "total_cases",
                sorter: (a, b) => a.total_cases - b.total_cases,
                render: (v) => (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-800">
                    {v} {v === 1 ? "case" : "cases"}
                  </span>
                ),
              },
            ]}
          />
        )}
      </div>
    </div>
  );
}
