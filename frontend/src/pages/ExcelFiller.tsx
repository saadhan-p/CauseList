import { useEffect, useRef, useState } from "react";
import {
  Button,
  Progress,
  Select,
  Table,
  Tag,
  Upload,
  message,
} from "antd";
import dayjs from "dayjs";
import {
  CheckCircle2,
  Clock,
  Download,
  FileSpreadsheet,
  Loader2,
  RefreshCw,
  Upload as UploadIcon,
  XCircle,
} from "lucide-react";
import {
  downloadBulkExcelTemplate,
  downloadEnrichedExcel,
  getBulkEnrichJobStatus,
  getBulkReports,
  getEcourtsComplexes,
  startBulkEnrichAsync,
} from "../services/api";
import type {
  BulkEnrichJobStatus,
  BulkEnrichRow,
  BulkReportItem,
  EcourtsComplexInfo,
} from "../types/causelist";

export function ExcelFiller() {
  const [complexes, setComplexes] = useState<EcourtsComplexInfo[]>([]);
  const [complexKey, setComplexKey] = useState<string>("auto");
  const [cacheHours, setCacheHours] = useState<number>(24);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [job, setJob] = useState<BulkEnrichJobStatus | null>(null);
  const [reports, setReports] = useState<BulkReportItem[]>([]);
  const [loadingReports, setLoadingReports] = useState(false);
  const pollTimerRef = useRef<number | null>(null);

  useEffect(() => {
    void getEcourtsComplexes().then(setComplexes).catch(() => {});
    void refreshReports();
    return () => {
      if (pollTimerRef.current !== null) {
        window.clearInterval(pollTimerRef.current);
      }
    };
  }, []);

  async function refreshReports() {
    setLoadingReports(true);
    try {
      const list = await getBulkReports();
      setReports(list);
    } catch {
      // ignore initial empty error
    } finally {
      setLoadingReports(false);
    }
  }

  function stopPolling() {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }

  async function handleStartEnrichment() {
    if (!selectedFile) {
      message.warning("Please select an Excel workbook (.xlsx, .xlsm, or .xls) first.");
      return;
    }
    stopPolling();
    setUploading(true);
    try {
      const started = await startBulkEnrichAsync(selectedFile, complexKey, cacheHours);
      setJob({
        job_id: started.job_id,
        status: "queued",
        processed: 0,
        total: 0,
        retrieved_count: 0,
        cache_hits: 0,
        current_step: "Queued workbook for eCourts enrichment...",
      });

      pollTimerRef.current = window.setInterval(async () => {
        try {
          const status = await getBulkEnrichJobStatus(started.job_id);
          setJob(status);
          if (status.status === "completed") {
            stopPolling();
            setUploading(false);
            const totalRows = status.total_rows ?? status.total;
            if ((status.retrieved_count ?? 0) === 0 && totalRows > 0) {
              message.warning(`Completed, but 0 of ${totalRows} cases were retrieved (see Error column).`);
            } else {
              message.success(`Enriched ${status.retrieved_count} of ${totalRows} cases`);
            }
            void refreshReports();
          } else if (status.status === "failed") {
            stopPolling();
            setUploading(false);
            message.error(status.error || "Bulk Excel enrichment failed");
          }
        } catch {
          stopPolling();
          setUploading(false);
          message.error("Lost connection while polling enrichment status");
        }
      }, 900);
    } catch (err: any) {
      setUploading(false);
      message.error(err?.response?.data?.detail || "Failed to upload Excel workbook");
    }
  }

  async function handleDownloadTemplate() {
    try {
      await downloadBulkExcelTemplate();
    } catch {
      message.error("Failed to download sample Excel template");
    }
  }

  async function handleDownloadReport(jobId: string) {
    try {
      await downloadEnrichedExcel(jobId);
    } catch {
      message.error("Failed to download enriched Excel file");
    }
  }

  const percent =
    job && job.total > 0
      ? Math.min(100, Math.round((job.processed / job.total) * 100))
      : job?.status === "completed"
      ? 100
      : 0;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 m-0">
            Excel Sheet Case Filler
          </h1>
          <p className="text-xs text-slate-500 mt-1 mb-0">
            Upload your case Excel sheet to auto-scrape Bengaluru eCourts status, hearing dates, parties, and export a 22-column workbook.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            icon={<Download size={14} />}
            onClick={handleDownloadTemplate}
            className="text-xs font-medium border-slate-200 text-slate-700"
          >
            Sample Template (.xlsx)
          </Button>
        </div>
      </div>

      {/* Upload & Options Card */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 shadow-xs space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          <div className="lg:col-span-7">
            <Upload.Dragger
              accept=".xlsx,.xlsm,.xls"
              maxCount={1}
              beforeUpload={(file) => {
                setSelectedFile(file);
                return false;
              }}
              onRemove={() => setSelectedFile(null)}
              fileList={
                selectedFile
                  ? [
                      {
                        uid: selectedFile.name,
                        name: selectedFile.name,
                        status: "done",
                      },
                    ]
                  : []
              }
              className="rounded-xl"
            >
              <div className="py-3 space-y-1.5">
                <div className="w-10 h-10 rounded-xl bg-slate-100 text-slate-700 mx-auto flex items-center justify-center">
                  <FileSpreadsheet size={20} />
                </div>
                <div className="text-xs font-semibold text-slate-800">
                  Click or drag an Excel file here (.xlsx, .xlsm, .xls)
                </div>
                <div className="text-[11px] text-slate-400">
                  Requires columns: <code className="text-slate-600">case_type</code>,{" "}
                  <code className="text-slate-600">case_number</code>,{" "}
                  <code className="text-slate-600">year</code> (or{" "}
                  <code className="text-slate-600">cnr_number</code>)
                </div>
              </div>
            </Upload.Dragger>
          </div>

          <div className="lg:col-span-5 space-y-3 bg-slate-50/70 rounded-xl border border-slate-200/70 p-4">
            <div>
              <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
                Target Court Complex
              </label>
              <Select
                className="w-full text-xs"
                value={complexKey}
                onChange={setComplexKey}
                options={[
                  { label: "Auto-detect across Bengaluru Complexes", value: "auto" },
                  ...complexes.map((c) => ({
                    label: `${c.short_name} — ${c.name}`,
                    value: c.key,
                  })),
                ]}
              />
            </div>

            <div>
              <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
                Cache Freshness
              </label>
              <Select
                className="w-full text-xs"
                value={cacheHours}
                onChange={setCacheHours}
                options={[
                  { label: "Use local cache up to 24 hours (Fastest)", value: 24 },
                  { label: "Use local cache up to 12 hours", value: 12 },
                  { label: "Force live scrape (bypass cache)", value: 0 },
                ]}
              />
            </div>

            <Button
              type="primary"
              block
              size="large"
              icon={<UploadIcon size={14} />}
              loading={uploading}
              disabled={!selectedFile}
              onClick={handleStartEnrichment}
              className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold mt-1"
            >
              {uploading ? "Filling Excel Sheet..." : "Scrape & Fill Excel Sheet"}
            </Button>
          </div>
        </div>
      </div>

      {/* Live Job Progress & Preview */}
      {job && (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              {job.status === "completed" ? (
                <CheckCircle2 size={18} className="text-emerald-600" />
              ) : job.status === "failed" ? (
                <XCircle size={18} className="text-rose-600" />
              ) : (
                <Loader2 size={18} className="text-slate-800 animate-spin" />
              )}
              <div>
                <div className="text-sm font-semibold text-slate-900">
                  {job.status === "completed"
                    ? "Excel Enrichment Complete"
                    : job.status === "failed"
                    ? "Excel Enrichment Failed"
                    : "Scraping eCourts & Filling Workbook..."}
                </div>
                <div className="text-xs text-slate-500">
                  {job.current_step || job.error || "Working..."}
                  {job.current_case ? ` (${job.current_case})` : ""}
                </div>
              </div>
            </div>

            {job.status === "completed" && job.download_url && (
              <Button
                type="primary"
                icon={<Download size={14} />}
                onClick={() => handleDownloadReport(job.job_id)}
                className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
              >
                Download Filled Excel (.xlsx)
              </Button>
            )}
          </div>

          <Progress
            percent={percent}
            status={
              job.status === "failed"
                ? "exception"
                : job.status === "completed"
                ? "success"
                : "active"
            }
            strokeColor={
              job.status === "failed"
                ? "#e11d48"
                : job.status === "completed"
                ? "#10b981"
                : "#0f172a"
            }
          />

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
            <div className="bg-slate-50 rounded-xl border border-slate-200/70 p-2.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Processed
              </div>
              <div className="text-sm font-bold text-slate-900 font-mono mt-0.5">
                {job.processed} / {job.total}
              </div>
            </div>
            <div className="bg-slate-50 rounded-xl border border-slate-200/70 p-2.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Retrieved
              </div>
              <div className="text-sm font-bold text-emerald-700 font-mono mt-0.5">
                {job.retrieved_count}
              </div>
            </div>
            <div className="bg-slate-50 rounded-xl border border-slate-200/70 p-2.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Cache Hits
              </div>
              <div className="text-sm font-bold text-blue-700 font-mono mt-0.5">
                {job.cache_hits}
              </div>
            </div>
            <div className="bg-slate-50 rounded-xl border border-slate-200/70 p-2.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                {job.status === "completed" ? "Elapsed" : "ETA"}
              </div>
              <div className="text-sm font-bold text-slate-700 font-mono mt-0.5 flex items-center justify-center gap-1">
                <Clock size={12} className="text-slate-400" />
                {job.status === "completed"
                  ? `${job.elapsed_seconds ?? 0}s`
                  : job.eta_seconds != null
                  ? `${job.eta_seconds}s`
                  : "--"}
              </div>
            </div>
          </div>

          {job.rows && job.rows.length > 0 && (
            <Table
              size="small"
              rowKey={(_, i) => String(i)}
              dataSource={job.rows}
              pagination={{ pageSize: 10 }}
              scroll={{ x: 900 }}
              columns={[
                {
                  title: "Case No.",
                  dataIndex: "case_number",
                  render: (v) => <span className="font-semibold text-slate-900">{v || "-"}</span>,
                },
                {
                  title: "CNR",
                  dataIndex: "cnr_number",
                  render: (v) => <span className="font-mono text-xs text-slate-600">{v || "-"}</span>,
                },
                {
                  title: "Parties",
                  render: (_, r) =>
                    r.petitioner_name || r.respondent_name
                      ? `${r.petitioner_name || "?"} vs ${r.respondent_name || "?"}`
                      : "-",
                },
                {
                  title: "Next Hearing",
                  dataIndex: "next_hearing_date",
                  render: (v) => <span className="text-xs font-medium">{v || "-"}</span>,
                },
                {
                  title: "Stage",
                  dataIndex: "current_case_stage",
                  render: (v) => (v ? <Tag color="blue">{v}</Tag> : "-"),
                },
                {
                  title: "Status",
                  dataIndex: "retrieval_status",
                  render: (v) => (
                    <Tag color={v === "Retrieved" ? "green" : "orange"}>{v || "-"}</Tag>
                  ),
                },
                {
                  title: "Error / Notes",
                  dataIndex: "retrieval_error",
                  render: (v: string | null, r: BulkEnrichRow) =>
                    v ? (
                      <span className="text-[11px] font-mono text-rose-600 break-words max-w-[260px] block">
                        {v.split("\n")[0]}
                      </span>
                    ) : r.retrieval_status === "Retrieved" ? (
                      <span className="text-xs text-emerald-600">OK</span>
                    ) : (
                      "-"
                    ),
                },
              ]}
            />
          )}
        </div>
      )}

      {/* Recent Generated Reports */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 sm:p-5 shadow-xs space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-900 m-0">
              Recent Generated Excel Reports
            </h3>
            <p className="text-xs text-slate-500 m-0 mt-0.5">
              Download previously enriched 22-column Excel workbooks.
            </p>
          </div>
          <Button
            size="small"
            icon={<RefreshCw size={13} className={loadingReports ? "animate-spin" : ""} />}
            onClick={refreshReports}
            className="text-xs"
          >
            Refresh
          </Button>
        </div>

        <Table
          size="small"
          rowKey="job_id"
          loading={loadingReports}
          dataSource={reports}
          pagination={{ pageSize: 8 }}
          locale={{ emptyText: "No Excel reports generated yet." }}
          columns={[
            {
              title: "Filename",
              dataIndex: "filename",
              render: (v) => <span className="font-mono text-xs font-semibold text-slate-800">{v}</span>,
            },
            {
              title: "Size",
              dataIndex: "size_bytes",
              render: (v: number) => <span className="text-xs text-slate-500">{(v / 1024).toFixed(1)} KB</span>,
            },
            {
              title: "Created",
              dataIndex: "created_at",
              render: (v: string) => (
                <span className="text-xs text-slate-500">
                  {v ? dayjs(v).format("MMM D, YYYY HH:mm") : "-"}
                </span>
              ),
            },
            {
              title: "Action",
              align: "right",
              render: (_, r) => (
                <Button
                  size="small"
                  icon={<Download size={13} />}
                  onClick={() => handleDownloadReport(r.job_id)}
                  className="text-xs"
                >
                  Download
                </Button>
              ),
            },
          ]}
        />
      </div>
    </div>
  );
}
