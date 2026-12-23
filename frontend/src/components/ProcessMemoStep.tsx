import { useEffect, useMemo, useRef, useState } from "react";
import { Button, Checkbox, Input, Select, Spin, Tag, message } from "antd";
import dayjs from "dayjs";
import { ArrowLeft, Download, ExternalLink, Eye, FileText, Printer, RefreshCw } from "lucide-react";
import {
  exportProcessMemoPdf,
  generateProcessMemoPdfBlob,
  previewProcessMemoPages,
} from "../services/api";
import type { CauseListRecord, ProcessMemoItem } from "../types/causelist";

interface Props {
  lawyerName: string;
  hearingDate: string;
  records: CauseListRecord[];
  onBack: () => void;
}

interface EditableMemoRow extends ProcessMemoItem {
  key: string;
  selected: boolean;
  originalCaseNumber: string;
  originalCourtHall: string;
  originalCourtName: string;
  caseStage: string;
}

function parseHallNumber(courtHall: string): string {
  const upper = (courtHall || "").trim().toUpperCase();
  const m = upper.match(/SCCH[\s.-]*0*(\d+[A-Z]?)/);
  if (m) return m[1];
  const m2 = upper.match(/(\d+)$/);
  if (m2) return m2[1].replace(/^0+/, "") || m2[1];
  return upper;
}

function parseCaseParts(caseNumber: string): { prefix: string; num: string; year: string } {
  const cleaned = (caseNumber || "").trim();
  const m = cleaned.match(/^([A-Za-z.\s-]+?)[/\s]+(\d+)[/\s-]+(\d{2,4})$/);
  if (m) {
    let prefix = m[1].replace(/\s+/g, "").toUpperCase();
    if (prefix === "C" || prefix === "C.C" || prefix === "C.C.") {
      prefix = "CC";
    }
    return { prefix, num: m[2], year: m[3] };
  }
  const m2 = cleaned.match(/^(\d+)[/\s-]+(\d{2,4})$/);
  if (m2) {
    return { prefix: "CC", num: m2[1], year: m2[2] };
  }
  return { prefix: "CC", num: cleaned, year: "" };
}

export function isProcessMemoStage(caseStage: string): boolean {
  const upper = (caseStage || "").trim().toUpperCase();
  return (
    upper.includes("FOR STEPS") ||
    upper.includes("STEPS") ||
    upper.includes("SUMMONS") ||
    upper.includes("NBW")
  );
}

function buildInitialRows(records: CauseListRecord[], defaultDateStr: string): EditableMemoRow[] {
  return records
    .filter((rec) => isProcessMemoStage(rec.case_stage || ""))
    .map((rec, idx) => {
    const parts = parseCaseParts(rec.case_number);
    const stageUpper = (rec.case_stage || "").toUpperCase();
    const processType: "SUMMONS" | "NBW" = stageUpper.includes("NBW") ? "NBW" : "SUMMONS";
    return {
      key: `${rec.case_number}_${rec.court_hall}_${idx}`,
      selected: true,
      originalCaseNumber: rec.case_number || "Unnumbered",
      originalCourtHall: rec.court_hall || "",
      originalCourtName: rec.court_name || "",
      caseStage: rec.case_stage || "GENERAL",
      court_hall_number: parseHallNumber(rec.court_hall),
      case_prefix: parts.prefix,
      case_number_part: parts.num,
      case_year: parts.year,
      petitioner: rec.petitioner || "",
      respondent: rec.respondent || "",
      process_type: processType,
      process_fee: "₹2",
      party_witness: "",
      memo_date: defaultDateStr,
    };
  });
}

export function ProcessMemoStep({ lawyerName, hearingDate, records, onBack: _onBack }: Props) {
  const formattedDefaultDate = dayjs(hearingDate).isValid()
    ? dayjs(hearingDate).format("DD/MM/YYYY")
    : dayjs().format("DD/MM/YYYY");

  const [rows, setRows] = useState<EditableMemoRow[]>(() =>
    buildInitialRows(records, formattedDefaultDate)
  );
  const [stageFilter, setStageFilter] = useState<string>("ALL");
  const [courtHallFilter, setCourtHallFilter] = useState<string>("ALL");
  const [courtNameFilter, setCourtNameFilter] = useState<string>("ALL");
  const [batchDate, setBatchDate] = useState<string>(formattedDefaultDate);
  const [batchFee, setBatchFee] = useState<"₹2" | "₹3">("₹2");
  const [downloadingAll, setDownloadingAll] = useState(false);
  const [printingAll, setPrintingAll] = useState(false);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);

  // Live PDF preview state
  const [previewMode, setPreviewMode] = useState<"single" | "all">("single");
  const [previewKey, setPreviewKey] = useState<string | null>(null);
  const [previewLabel, setPreviewLabel] = useState<string>("");
  const [previewPages, setPreviewPages] = useState<string[]>([]);
  const [previewTotalPages, setPreviewTotalPages] = useState<number>(0);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [openingPdf, setOpeningPdf] = useState(false);
  const [mobilePane, setMobilePane] = useState<"forms" | "preview">("forms");

  const previewRequestIdRef = useRef<number>(0);

  useEffect(() => {
    const initial = buildInitialRows(records, formattedDefaultDate);
    setRows(initial);
    setCourtHallFilter("ALL");
    setCourtNameFilter("ALL");
    setStageFilter("ALL");
    setMobilePane("forms");
    if (initial.length > 0) {
      setPreviewMode("single");
      setPreviewKey(initial[0].key);
      void loadPreviewForItems([initial[0]], `#1 • ${initial[0].originalCaseNumber}`);
    }
  }, [records, formattedDefaultDate]);

  const courtHalls = useMemo(() => {
    const s = new Set<string>();
    for (const r of rows) {
      s.add(r.originalCourtHall?.trim() || "General Court Hall");
    }
    return Array.from(s).sort();
  }, [rows]);

  const courtNames = useMemo(() => {
    const s = new Set<string>();
    for (const r of rows) {
      s.add(r.originalCourtName?.trim() || "Unknown Court");
    }
    return Array.from(s).sort();
  }, [rows]);

  const stages = useMemo(() => {
    const s = new Set<string>();
    for (const r of rows) {
      if (r.caseStage) s.add(r.caseStage);
    }
    return Array.from(s).sort();
  }, [rows]);

  const visibleRows = useMemo(() => {
    return rows.filter((r) => {
      const hall = r.originalCourtHall?.trim() || "General Court Hall";
      const court = r.originalCourtName?.trim() || "Unknown Court";
      const matchesHall = courtHallFilter === "ALL" || hall === courtHallFilter;
      const matchesCourt = courtNameFilter === "ALL" || court === courtNameFilter;
      const matchesStage = stageFilter === "ALL" || r.caseStage === stageFilter;
      return matchesHall && matchesCourt && matchesStage;
    });
  }, [rows, courtHallFilter, courtNameFilter, stageFilter]);

  const selectedVisibleCount = useMemo(
    () => visibleRows.filter((r) => r.selected).length,
    [visibleRows]
  );

  function toPayloadItem(r: EditableMemoRow): ProcessMemoItem {
    const hallNumber = r.court_hall_number.trim();
    return {
      court_hall_number: /^ACJM\b/i.test(r.originalCourtHall.trim())
        ? `ACJM-${hallNumber}`
        : hallNumber,
      case_prefix: r.case_prefix,
      case_number_part: r.case_number_part,
      case_year: r.case_year,
      petitioner: r.petitioner,
      respondent: r.respondent,
      process_type: r.process_type,
      process_fee: r.process_fee,
      party_witness: r.party_witness,
      memo_date: r.memo_date,
    };
  }

  async function loadPreviewForItems(items: EditableMemoRow[], label: string) {
    if (items.length === 0) return;
    const reqId = ++previewRequestIdRef.current;
    setPreviewLoading(true);
    setPreviewLabel(label);
    try {
      const data = await previewProcessMemoPages({
        lawyer_name: lawyerName,
        hearing_date: hearingDate,
        items: items.map(toPayloadItem),
      });
      if (reqId !== previewRequestIdRef.current) return;
      setPreviewPages(data.preview_pages || []);
      setPreviewTotalPages(data.total_pages || data.preview_pages?.length || 0);
    } catch {
      if (reqId === previewRequestIdRef.current) {
        message.error("Failed to generate PDF preview.");
      }
    } finally {
      if (reqId === previewRequestIdRef.current) {
        setPreviewLoading(false);
      }
    }
  }

  function handlePreviewSingle(row: EditableMemoRow, index: number, focusMobile = true) {
    setPreviewMode("single");
    setPreviewKey(row.key);
    if (focusMobile) {
      setMobilePane("preview");
    }
    void loadPreviewForItems([row], `#${index + 1} • ${row.originalCaseNumber}`);
  }

  function handlePreviewAllSelected() {
    const chosen = visibleRows.filter((r) => r.selected);
    if (chosen.length === 0) {
      message.warning("Select at least one case to preview.");
      return;
    }
    setPreviewMode("all");
    setPreviewKey(null);
    setMobilePane("preview");
    void loadPreviewForItems(chosen, `All Selected (${chosen.length} pages)`);
  }

  function handleRefreshPreview() {
    if (previewMode === "all") {
      handlePreviewAllSelected();
      return;
    }
    const idx = visibleRows.findIndex((r) => r.key === previewKey);
    const target = idx >= 0 ? visibleRows[idx] : visibleRows[0];
    if (target) {
      handlePreviewSingle(target, idx >= 0 ? idx : 0, false);
    }
  }

  async function handleOpenPreviewPdf() {
    const targetItems =
      previewMode === "all"
        ? visibleRows.filter((r) => r.selected)
        : visibleRows.filter((r) => r.key === previewKey);
    const items = targetItems.length > 0 ? targetItems : visibleRows.slice(0, 1);
    if (items.length === 0) return;
    setOpeningPdf(true);
    try {
      const blob = await generateProcessMemoPdfBlob({
        lawyer_name: lawyerName,
        hearing_date: hearingDate,
        items: items.map(toPayloadItem),
      });
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener,noreferrer");
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      message.error("Failed to open PDF document.");
    } finally {
      setOpeningPdf(false);
    }
  }

  function updateRow(key: string, patch: Partial<EditableMemoRow>) {
    setRows((prev) => prev.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  }

  function handleSelectAllVisible(checked: boolean) {
    const visibleKeys = new Set(visibleRows.map((r) => r.key));
    setRows((prev) =>
      prev.map((r) => (visibleKeys.has(r.key) ? { ...r, selected: checked } : r))
    );
  }

  function handleApplyBatchDate() {
    if (!batchDate.trim()) return;
    setRows((prev) => prev.map((r) => ({ ...r, memo_date: batchDate.trim() })));
    message.success(`Applied date ${batchDate.trim()} to all case forms`);
  }

  function handleApplyBatchFee(feeVal: "₹2" | "₹3" = batchFee) {
    setBatchFee(feeVal);
    setRows((prev) => prev.map((r) => ({ ...r, process_fee: feeVal })));
    message.success(`Applied process fee ${feeVal} to all case forms`);
  }

  const activePreviewRow = useMemo(() => {
    if (previewMode !== "single" || !previewKey) return null;
    const idx = visibleRows.findIndex((r) => r.key === previewKey);
    return idx >= 0 ? { row: visibleRows[idx], index: idx } : null;
  }, [previewMode, previewKey, visibleRows]);

  const activePreviewSignature = activePreviewRow
    ? JSON.stringify(toPayloadItem(activePreviewRow.row))
    : "";

  useEffect(() => {
    if (!activePreviewRow || !activePreviewSignature) return;
    const timer = window.setTimeout(() => {
      void loadPreviewForItems(
        [activePreviewRow.row],
        `#${activePreviewRow.index + 1} • ${activePreviewRow.row.originalCaseNumber}`
      );
    }, 300);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activePreviewSignature, previewKey, previewMode]);

  async function handleDownloadAll() {
    const chosen = visibleRows.filter((r) => r.selected);
    if (chosen.length === 0) {
      message.warning("Select at least one case to generate the Process Memo PDF.");
      return;
    }
    setDownloadingAll(true);
    try {
      await exportProcessMemoPdf({
        lawyer_name: lawyerName,
        hearing_date: hearingDate,
        items: chosen.map(toPayloadItem),
      });
      message.success(`Generated Process Memo PDF (${chosen.length} page(s))`);
    } catch {
      message.error("Failed to generate Process Memo PDF.");
    } finally {
      setDownloadingAll(false);
    }
  }

  async function handlePrintAll() {
    const chosen = visibleRows.filter((r) => r.selected);
    if (chosen.length === 0) {
      message.warning("Select at least one case to print the Process Memo PDF.");
      return;
    }
    setPrintingAll(true);
    try {
      const blob = await generateProcessMemoPdfBlob({
        lawyer_name: lawyerName,
        hearing_date: hearingDate,
        items: chosen.map(toPayloadItem),
      });
      const url = URL.createObjectURL(blob);
      const iframe = document.createElement("iframe");
      iframe.style.position = "fixed";
      iframe.style.right = "0";
      iframe.style.bottom = "0";
      iframe.style.width = "0";
      iframe.style.height = "0";
      iframe.style.border = "0";
      iframe.src = url;
      iframe.onload = () => {
        try {
          iframe.contentWindow?.focus();
          iframe.contentWindow?.print();
        } catch {
          window.open(url, "_blank");
        }
        setTimeout(() => {
          iframe.remove();
          URL.revokeObjectURL(url);
        }, 60_000);
      };
      document.body.appendChild(iframe);
    } catch {
      message.error("Failed to prepare Process Memo PDF for printing.");
    } finally {
      setPrintingAll(false);
    }
  }

  async function handleDownloadSingle(row: EditableMemoRow) {
    setDownloadingKey(row.key);
    try {
      const safeCase = row.originalCaseNumber.replace(/[^a-zA-Z0-9_-]+/g, "_");
      await exportProcessMemoPdf(
        {
          lawyer_name: lawyerName,
          hearing_date: hearingDate,
          items: [toPayloadItem(row)],
        },
        `process_memo_${safeCase}.pdf`
      );
      message.success(`Downloaded Process Memo for ${row.originalCaseNumber}`);
    } catch {
      message.error(`Failed to export ${row.originalCaseNumber}`);
    } finally {
      setDownloadingKey(null);
    }
  }

  return (
    <div className="space-y-4">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 border border-slate-200/80 rounded-2xl p-3.5">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="min-w-0">
            <div className="text-xs font-bold text-slate-900">
              Fill Process Memo Forms — {lawyerName}
            </div>
            <div className="hidden sm:block text-[11px] text-slate-500">
              Edit any case on the left and inspect the live Process Memo PDF on the right.
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:flex sm:flex-wrap items-center justify-end gap-2 w-full sm:w-auto sm:ml-auto shrink-0">
          <Button
            size="large"
            icon={<Eye size={16} />}
            disabled={selectedVisibleCount === 0}
            onClick={handlePreviewAllSelected}
            className="w-full sm:w-auto text-sm font-semibold h-10 px-4 flex items-center justify-center"
          >
            Preview All ({selectedVisibleCount})
          </Button>
          <Button
            size="large"
            icon={<Printer size={16} />}
            loading={printingAll}
            disabled={selectedVisibleCount === 0}
            onClick={handlePrintAll}
            className="w-full sm:w-auto text-sm font-semibold h-10 px-4 flex items-center justify-center"
          >
            Print ({selectedVisibleCount})
          </Button>
          <Button
            type="primary"
            size="large"
            icon={<Download size={16} />}
            loading={downloadingAll}
            disabled={selectedVisibleCount === 0}
            onClick={handleDownloadAll}
            className="w-full sm:w-auto bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold h-10 px-4 flex items-center justify-center"
          >
            Download Filled PDF ({selectedVisibleCount}{" "}
            {selectedVisibleCount === 1 ? "page" : "pages"})
          </Button>
        </div>
      </div>

      {/* Batch Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200/80 rounded-xl p-3">
        <div className="flex items-center gap-3 flex-wrap">
          <Checkbox
            checked={visibleRows.length > 0 && selectedVisibleCount === visibleRows.length}
            indeterminate={
              selectedVisibleCount > 0 && selectedVisibleCount < visibleRows.length
            }
            onChange={(e) => handleSelectAllVisible(e.target.checked)}
          >
            <span className="text-xs font-semibold text-slate-700">
              Select All ({selectedVisibleCount}/{visibleRows.length})
            </span>
          </Checkbox>

          <Select
            size="small"
            value={courtHallFilter}
            onChange={setCourtHallFilter}
            className="w-44 text-xs"
            options={[
              { label: `All Court Halls (${rows.length})`, value: "ALL" },
              ...courtHalls.map((hall) => ({
                label: `${hall} (${
                  rows.filter(
                    (r) => (r.originalCourtHall?.trim() || "General Court Hall") === hall
                  ).length
                })`,
                value: hall,
              })),
            ]}
          />

          <Select
            size="small"
            value={courtNameFilter}
            onChange={setCourtNameFilter}
            className="w-48 text-xs"
            options={[
              { label: `All Court Names (${rows.length})`, value: "ALL" },
              ...courtNames.map((court) => ({
                label: `${court} (${
                  rows.filter(
                    (r) => (r.originalCourtName?.trim() || "Unknown Court") === court
                  ).length
                })`,
                value: court,
              })),
            ]}
          />

          <Select
            size="small"
            value={stageFilter}
            onChange={setStageFilter}
            className="w-44 text-xs"
            options={[
              { label: `All Stages (${rows.length})`, value: "ALL" },
              ...stages.map((st) => ({
                label: `${st} (${rows.filter((r) => r.caseStage === st).length})`,
                value: st,
              })),
            ]}
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] text-slate-500 font-medium">Process Fee:</span>
            <Select
              size="small"
              value={batchFee}
              onChange={(val: "₹2" | "₹3") => handleApplyBatchFee(val)}
              className="w-20 text-xs"
              options={[
                { label: "₹2", value: "₹2" },
                { label: "₹3", value: "₹3" },
              ]}
            />
          </div>

          <span className="text-[11px] text-slate-500 font-medium ml-1">Filing Date:</span>
          <Input
            size="small"
            value={batchDate}
            onChange={(e) => setBatchDate(e.target.value)}
            placeholder="DD/MM/YYYY"
            style={{ width: 115 }}
            className="text-xs font-mono"
          />
          <Button size="small" onClick={handleApplyBatchDate} className="text-xs">
            Apply to All
          </Button>
        </div>
      </div>

      {/* Mobile View Switcher (Edit Forms vs Live PDF Preview) */}
      <div className="lg:hidden grid grid-cols-2 gap-1.5 bg-slate-100 p-1 rounded-xl border border-slate-200/70">
        <button
          type="button"
          onClick={() => setMobilePane("forms")}
          className={`py-2 px-3 rounded-lg text-xs font-semibold transition-all flex items-center justify-center gap-1.5 border-0 cursor-pointer ${
            mobilePane === "forms"
              ? "bg-white text-slate-900 shadow-xs"
              : "bg-transparent text-slate-600"
          }`}
        >
          <FileText size={13} />
          <span>Edit Forms ({visibleRows.length})</span>
        </button>
        <button
          type="button"
          onClick={() => setMobilePane("preview")}
          className={`py-2 px-3 rounded-lg text-xs font-semibold transition-all flex items-center justify-center gap-1.5 border-0 cursor-pointer ${
            mobilePane === "preview"
              ? "bg-slate-900 text-white shadow-xs"
              : "bg-transparent text-slate-600"
          }`}
        >
          <Eye size={13} />
          <span>PDF Preview</span>
        </button>
      </div>

      {/* Split Layout: Editable Forms (Left) + Live PDF Preview (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left: Individual Case Form Cards */}
        <div
          className={`lg:col-span-7 space-y-3 lg:max-h-[62vh] lg:overflow-y-auto lg:pr-1 ${
            mobilePane === "forms" ? "block" : "hidden lg:block"
          }`}
        >
          {visibleRows.map((row, idx) => {
            const isPreviewing = previewMode === "single" && previewKey === row.key;
            return (
              <div
                key={row.key}
                className={`rounded-xl border p-3.5 transition-colors space-y-3 ${
                  isPreviewing
                    ? "bg-white border-slate-900 ring-1 ring-slate-900/15 shadow-xs"
                    : row.selected
                    ? "bg-white border-slate-200 shadow-xs"
                    : "bg-slate-50/70 border-slate-200/60 opacity-70"
                }`}
              >
                {/* Card Header */}
                <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
                  <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
                    <Checkbox
                      checked={row.selected}
                      onChange={(e) => updateRow(row.key, { selected: e.target.checked })}
                    />
                    <span className="text-xs font-bold text-slate-900">
                      #{idx + 1} • {row.originalCaseNumber}
                    </span>
                    <Tag className="text-[10px] font-mono m-0">
                      {row.originalCourtHall || "SCCH"}
                    </Tag>
                    <Tag
                      color={row.process_type === "NBW" ? "red" : "blue"}
                      className="text-[10px] m-0"
                    >
                      {row.caseStage}
                    </Tag>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <Button
                      size="small"
                      type={isPreviewing ? "primary" : "default"}
                      icon={<Eye size={12} />}
                      onClick={() => handlePreviewSingle(row, idx)}
                      className={
                        isPreviewing
                          ? "bg-slate-900 text-white text-[11px]"
                          : "text-[11px] font-medium"
                      }
                    >
                      Preview
                    </Button>
                    <Button
                      size="small"
                      icon={<FileText size={12} />}
                      loading={downloadingKey === row.key}
                      onClick={() => handleDownloadSingle(row)}
                      className="text-[11px] font-medium"
                    >
                      PDF
                    </Button>
                  </div>
                </div>

                {/* Editable Fields matching the Process Memo PDF */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      SCCH No.
                    </label>
                    <Input
                      size="small"
                      value={row.court_hall_number}
                      onChange={(e) => updateRow(row.key, { court_hall_number: e.target.value })}
                      placeholder="11"
                      className="text-xs font-mono"
                    />
                  </div>

                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Prefix
                    </label>
                    <Input
                      size="small"
                      value={row.case_prefix}
                      onChange={(e) => updateRow(row.key, { case_prefix: e.target.value })}
                      placeholder="CC"
                      className="text-xs font-mono"
                    />
                  </div>

                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Case No.
                    </label>
                    <Input
                      size="small"
                      value={row.case_number_part}
                      onChange={(e) => updateRow(row.key, { case_number_part: e.target.value })}
                      placeholder="17315"
                      className="text-xs font-mono"
                    />
                  </div>

                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Year
                    </label>
                    <Input
                      size="small"
                      value={row.case_year}
                      onChange={(e) => updateRow(row.key, { case_year: e.target.value })}
                      placeholder="2024"
                      className="text-xs font-mono"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Process
                    </label>
                    <Select
                      size="small"
                      className="w-full text-xs"
                      value={row.process_type}
                      onChange={(val) => updateRow(row.key, { process_type: val })}
                      options={[
                        { label: "SUMMONS", value: "SUMMONS" },
                        { label: "NBW", value: "NBW" },
                      ]}
                    />
                  </div>

                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Process Fee
                    </label>
                    <Select
                      size="small"
                      className="w-full text-xs"
                      value={row.process_fee}
                      onChange={(val: "₹2" | "₹3") => updateRow(row.key, { process_fee: val })}
                      options={[
                        { label: "₹2", value: "₹2" },
                        { label: "₹3", value: "₹3" },
                      ]}
                    />
                  </div>

                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Date
                    </label>
                    <Input
                      size="small"
                      value={row.memo_date}
                      onChange={(e) => updateRow(row.key, { memo_date: e.target.value })}
                      placeholder="DD/MM/YYYY"
                      className="text-xs font-mono"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Petitioner / Complainant
                    </label>
                    <Input
                      size="small"
                      value={row.petitioner}
                      onChange={(e) => updateRow(row.key, { petitioner: e.target.value })}
                      placeholder="Complainant name"
                      className="text-xs"
                    />
                  </div>

                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Respondent / Accused
                    </label>
                    <Input
                      size="small"
                      value={row.respondent}
                      onChange={(e) => updateRow(row.key, { respondent: e.target.value })}
                      placeholder="Accused / Respondent name"
                      className="text-xs"
                    />
                  </div>

                  <div>
                    <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-0.5">
                      Party Witness (Optional)
                    </label>
                    <Input
                      size="small"
                      value={row.party_witness}
                      onChange={(e) => updateRow(row.key, { party_witness: e.target.value })}
                      placeholder="Leave blank or enter name"
                      className="text-xs"
                    />
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Right: Live PDF Preview Pane */}
        <div
          className={`lg:col-span-5 bg-slate-50 border border-slate-200/80 rounded-2xl p-3 space-y-2.5 ${
            mobilePane === "preview" ? "block" : "hidden lg:block"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0 flex items-center gap-2">
              <Button
                size="small"
                icon={<ArrowLeft size={12} />}
                onClick={() => setMobilePane("forms")}
                className="lg:hidden text-[11px]"
              >
                Forms
              </Button>
              <div className="min-w-0">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Live PDF Preview
                </div>
                <div className="text-xs font-semibold text-slate-800 truncate">
                  {previewLabel || "Select a case to preview"}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <Button
                size="small"
                icon={<ExternalLink size={12} />}
                loading={openingPdf}
                disabled={previewPages.length === 0}
                onClick={handleOpenPreviewPdf}
                className="text-[11px]"
              >
                Open PDF
              </Button>
              <Button
                size="small"
                icon={<RefreshCw size={12} className={previewLoading ? "animate-spin" : ""} />}
                loading={previewLoading}
                onClick={handleRefreshPreview}
                className="text-[11px]"
              >
                Refresh
              </Button>
            </div>
          </div>

          <div className="relative w-full h-[58vh] lg:h-[56vh] rounded-xl border border-slate-200 bg-slate-100/80 overflow-y-auto p-2.5 space-y-3">
            {previewLoading && (
              <div className="sticky top-0 inset-x-0 bg-white/85 z-10 rounded-lg py-3 flex items-center justify-center gap-2 border border-slate-200/70">
                <Spin size="small" />
                <span className="text-xs text-slate-600">Rendering Process Memo PDF...</span>
              </div>
            )}
            {previewPages.length > 0 ? (
              <>
                {previewPages.map((src, idx) => (
                  <div
                    key={idx}
                    className="bg-white rounded-lg border border-slate-200 shadow-xs overflow-hidden"
                  >
                    {previewPages.length > 1 && (
                      <div className="px-2.5 py-1 bg-slate-50 border-b border-slate-100 text-[10px] font-semibold text-slate-500">
                        Page {idx + 1} of {previewTotalPages}
                      </div>
                    )}
                    <img
                      src={src}
                      alt={`Process Memo Page ${idx + 1}`}
                      className="w-full h-auto block select-none"
                    />
                  </div>
                ))}
                {previewTotalPages > previewPages.length && (
                  <div className="text-center text-[11px] text-slate-500 py-2">
                    Showing first {previewPages.length} of {previewTotalPages} pages in preview. Download PDF for all pages.
                  </div>
                )}
              </>
            ) : !previewLoading ? (
              <div className="w-full h-full flex items-center justify-center text-xs text-slate-400">
                Click Preview on any case to view the filled PDF.
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
