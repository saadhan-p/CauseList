import { useEffect, useMemo, useState } from "react";
import { Button, DatePicker, Table } from "antd";
import dayjs from "dayjs";
import { AlertCircle, CheckCircle2, RefreshCw, RotateCcw } from "lucide-react";
import { getEcourtsSyncBoards } from "../services/api";
import type {
  EcourtsComplexInfo,
  EcourtsSyncBoardsResponse,
} from "../types/causelist";

interface FailedBoardRow {
  complex_key: string;
  est_code: string;
  court_no: string;
  court_name?: string | null;
  list_type: string;
  error?: string | null;
  updated_at?: string | null;
}

interface Props {
  selectedDate: string;
  onDateChange: (date: string) => void;
  complexes: EcourtsComplexInfo[];
  refreshSignal: number;
  retrying: boolean;
  onRetryAllFailed: (dateStr: string) => void;
  onRetrySingleBoard: (dateStr: string, board: FailedBoardRow) => void;
}

export function ErrorsDiagnosticsViewer({
  selectedDate,
  onDateChange,
  complexes,
  refreshSignal,
  retrying,
  onRetryAllFailed,
  onRetrySingleBoard,
}: Props) {
  const [data, setData] = useState<EcourtsSyncBoardsResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const complexNameMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const c of complexes) {
      map[c.key] = c.short_name;
    }
    return map;
  }, [complexes]);

  async function loadDiagnostics() {
    setLoading(true);
    try {
      const res = await getEcourtsSyncBoards(selectedDate);
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadDiagnostics();
  }, [selectedDate, refreshSignal]);

  const failedBoards: FailedBoardRow[] = data?.failed_boards || [];
  const formattedEcDate = dayjs(selectedDate).isValid()
    ? dayjs(selectedDate).format("DD-MM-YYYY")
    : selectedDate;

  return (
    <div className="space-y-4">
      {/* Top Toolbar Card */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-slate-600">
              Board Diagnostics Date:
            </span>
            <DatePicker
              size="small"
              format="DD/MM/YYYY"
              value={dayjs(selectedDate)}
              onChange={(d) => d && onDateChange(d.format("YYYY-MM-DD"))}
              allowClear={false}
              className="text-xs"
            />
          </div>
          {data && (
            <div className="flex items-center gap-2 text-xs text-slate-500 font-mono">
              <span>
                {data.done}/{data.total} boards done
              </span>
              <span>•</span>
              <span className={failedBoards.length > 0 ? "text-rose-600 font-semibold" : "text-emerald-600 font-semibold"}>
                {failedBoards.length} error{failedBoards.length === 1 ? "" : "s"}
              </span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="small"
            icon={<RefreshCw size={13} className={loading ? "animate-spin" : ""} />}
            onClick={() => void loadDiagnostics()}
            className="text-xs"
          >
            Refresh
          </Button>
          {failedBoards.length > 0 && (
            <Button
              type="primary"
              size="small"
              icon={<RotateCcw size={13} />}
              loading={retrying}
              onClick={() => onRetryAllFailed(selectedDate)}
              className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold px-3.5"
            >
              Retry All Failed ({failedBoards.length})
            </Button>
          )}
        </div>
      </div>

      {/* Error Table / Clean Empty State */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 shadow-xs">
        {failedBoards.length === 0 && !loading ? (
          <div className="py-12 text-center space-y-2">
            <div className="w-10 h-10 rounded-full bg-emerald-50 text-emerald-600 mx-auto flex items-center justify-center">
              <CheckCircle2 size={18} />
            </div>
            <div className="text-sm font-semibold text-slate-800">
              No failed board errors recorded for {formattedEcDate}.
            </div>
            <p className="text-xs text-slate-400 max-w-md mx-auto">
              All synced eCourts boards completed cleanly for this date, or no sync run has been executed yet.
            </p>
          </div>
        ) : (
          <Table
            rowKey={(r) => `${r.complex_key}_${r.est_code}_${r.court_no}_${r.list_type}`}
            size="small"
            loading={loading}
            dataSource={failedBoards}
            pagination={{ pageSize: 20 }}
            scroll={{ x: 860 }}
            columns={[
              {
                title: "COMPLEX",
                dataIndex: "complex_key",
                width: 145,
                render: (v: string) => (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-50 text-slate-800 border border-slate-200/80">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0" />
                    {complexNameMap[v] || v}
                  </span>
                ),
              },
              {
                title: "COURT / EST",
                width: 240,
                render: (_, r) => (
                  <div className="space-y-0.5 max-w-[240px]">
                    <div className="font-mono text-xs font-semibold text-slate-900">
                      {r.court_no}
                      {r.est_code ? ` (est: ${r.est_code})` : ""}
                    </div>
                    <div className="text-[11px] text-slate-500 truncate" title={r.court_name || ""}>
                      {r.court_name || "-"}
                    </div>
                  </div>
                ),
              },
              {
                title: "LIST",
                dataIndex: "list_type",
                width: 90,
                render: (v: string) => (
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-700">
                    {v}
                  </span>
                ),
              },
              {
                title: "ERROR REASON",
                dataIndex: "error",
                render: (v: string) => (
                  <div className="flex items-start gap-1.5 font-mono text-[11px] text-rose-600 break-words max-w-[320px]">
                    <AlertCircle size={13} className="shrink-0 mt-0.5 text-rose-500" />
                    <span>{v || "Unknown error"}</span>
                  </div>
                ),
              },
              {
                title: "UPDATED",
                dataIndex: "updated_at",
                width: 145,
                render: (v: string) => (
                  <span className="font-mono text-[11px] text-slate-400">
                    {v || "-"}
                  </span>
                ),
              },
              {
                title: "ACTION",
                width: 90,
                align: "right",
                render: (_, r) => (
                  <Button
                    size="small"
                    icon={<RotateCcw size={12} />}
                    loading={retrying}
                    onClick={() => onRetrySingleBoard(selectedDate, r)}
                    className="text-xs font-medium"
                  >
                    Retry
                  </Button>
                ),
              },
            ]}
          />
        )}
      </div>
    </div>
  );
}
