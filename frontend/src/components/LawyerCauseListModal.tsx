import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Button, DatePicker, Modal, Select, message } from "antd";
import dayjs from "dayjs";
import { jsPDF } from "jspdf";
import {
  ArrowLeft,
  Clipboard,
  ClipboardCheck,
  Download,
  FileText,
  ListFilter,
  Plus,
  Printer,
  Search,
  User,
  X,
} from "lucide-react";
import {
  getFrequentLawyers,
  getLawyerReport,
  getStoredDates,
  searchCauseList,
  trackMakeListFetch,
} from "../services/api";
import type { CauseListRecord, FrequentLawyerItem } from "../types/causelist";
import { ProcessMemoStep, isProcessMemoStage } from "./ProcessMemoStep";

interface Props {
  open: boolean;
  onClose: () => void;
  initialLawyerName?: string;
  initialDate: string;
  availableLawyers?: string[];
}

interface GroupedCourtHall {
  courtHall: string;
  stages: {
    stage: string;
    petitioners: {
      petitioner: string;
      cases: string[];
    }[];
  }[];
  totalCases: number;
}

export function LawyerCauseListModal({
  open,
  onClose,
  initialLawyerName = "",
  initialDate,
  availableLawyers = [],
}: Props) {
  const [lawyerName, setLawyerName] = useState(initialLawyerName);
  const [selectedNames, setSelectedNames] = useState<string[]>(() =>
    initialLawyerName.trim() ? [initialLawyerName.trim()] : []
  );
  const [hearingDate, setHearingDate] = useState(initialDate);
  const [loading, setLoading] = useState(false);
  const [matchedRecords, setMatchedRecords] = useState<CauseListRecord[]>([]);
  const [searchedLawyer, setSearchedLawyer] = useState("");
  const [courtHallFilter, setCourtHallFilter] = useState<string>("ALL");
  const [courtNameFilter, setCourtNameFilter] = useState<string>("ALL");
  const [districtFilter, setDistrictFilter] = useState<string>("ALL");
  const [copied, setCopied] = useState(false);
  const [step, setStep] = useState<"list" | "memo">("list");
  const [frequentLawyers, setFrequentLawyers] = useState<FrequentLawyerItem[]>([]);
  const [allDateLawyers, setAllDateLawyers] = useState<string[]>([]);
  const [storedDates, setStoredDates] = useState<string[]>([]);
  const storedDateSet = useMemo(() => new Set(storedDates), [storedDates]);
  const hasPrintableSheet = Boolean(
    open && step === "list" && searchedLawyer && matchedRecords.length > 0
  );

  useEffect(() => {
    if (hasPrintableSheet) {
      document.body.classList.add("printing-causelist-sheet");
    } else {
      document.body.classList.remove("printing-causelist-sheet");
    }
    return () => {
      document.body.classList.remove("printing-causelist-sheet");
    };
  }, [hasPrintableSheet]);

  useEffect(() => {
    if (open) {
      setStep("list");
      setCourtHallFilter("ALL");
      setCourtNameFilter("ALL");
      setDistrictFilter("ALL");
      const nameToUse = initialLawyerName || lawyerName;
      setHearingDate(initialDate);
      if (initialLawyerName.trim()) {
        const initialList = [initialLawyerName.trim()];
        setSelectedNames(initialList);
        setLawyerName("");
        void handleGenerate(initialList, initialDate);
      } else if (selectedNames.length > 0) {
        void handleGenerate(selectedNames, initialDate);
      } else if (nameToUse.trim()) {
        void handleGenerate([nameToUse.trim()], initialDate);
      }
    }
  }, [open, initialLawyerName, initialDate]);

  useEffect(() => {
    if (!open || step !== "memo") return;
    window.history.pushState({ makeListStep: "memo" }, "");
    const handlePopState = () => {
      setStep("list");
    };
    window.addEventListener("popstate", handlePopState);
    return () => {
      window.removeEventListener("popstate", handlePopState);
    };
  }, [open, step]);

  useEffect(() => {
    if (!open) return;
    let active = true;
    void getStoredDates()
      .then((dates) => {
        if (active) setStoredDates(dates);
      })
      .catch(() => {
        if (active) setStoredDates([]);
      });
    return () => {
      active = false;
    };
  }, [open]);

  useEffect(() => {
    if (!open || !hearingDate) return;
    let active = true;
    void getFrequentLawyers(hearingDate, 8)
      .then((items) => {
        if (active) setFrequentLawyers(items);
      })
      .catch(() => {
        if (active) setFrequentLawyers([]);
      });
    void getLawyerReport(hearingDate)
      .then((items) => {
        if (active) {
          setAllDateLawyers(items.map((i) => i.lawyer_name).filter(Boolean));
        }
      })
      .catch(() => {
        if (active) setAllDateLawyers([]);
      });
    return () => {
      active = false;
    };
  }, [open, hearingDate]);

  function normalizeUniqueNames(names: string[]): string[] {
    const seen = new Set<string>();
    const result: string[] = [];
    for (const raw of names) {
      const trimmed = raw.trim();
      if (!trimmed) continue;
      const key = trimmed.toLowerCase();
      if (!seen.has(key)) {
        seen.add(key);
        result.push(trimmed);
      }
    }
    return result;
  }

  function handleAddName(rawName?: string) {
    const candidate = (rawName ?? lawyerName).trim();
    if (!candidate) {
      message.warning("Please enter or select a lawyer name first.");
      return;
    }
    const next = normalizeUniqueNames([...selectedNames, candidate]);
    setSelectedNames(next);
    setLawyerName("");
  }

  function handleRemoveName(nameToRemove: string) {
    const next = selectedNames.filter(
      (n) => n.toLowerCase() !== nameToRemove.toLowerCase()
    );
    setSelectedNames(next);
  }

  async function handleGenerate(namesInput: string | string[], date: string) {
    const rawList = Array.isArray(namesInput) ? namesInput : [namesInput];
    const names = normalizeUniqueNames(rawList);
    if (names.length === 0) {
      message.warning("Please enter or select at least one lawyer name.");
      return;
    }

    setLoading(true);
    setStep("list");
    setCourtHallFilter("ALL");
    setCourtNameFilter("ALL");
    setDistrictFilter("ALL");
    try {
      const results = await Promise.all(
        names.map((n) =>
          searchCauseList({
            hearing_date: date,
            lawyer_name: n,
            page_size: 100,
          })
        )
      );

      const dedupedMap = new Map<string, CauseListRecord>();
      for (const list of results) {
        for (const rec of list.items) {
          const key = `${rec.hearing_date}::${rec.court_hall}::${rec.case_number}::${rec.petitioner}::${rec.respondent}`;
          if (!dedupedMap.has(key)) {
            dedupedMap.set(key, rec);
          }
        }
      }
      const records = Array.from(dedupedMap.values());
      const displayLabel = names[0];
      setMatchedRecords(records);
      setSearchedLawyer(displayLabel);
      void trackMakeListFetch(names).catch(() => {});
      if (records.length === 0) {
        message.info(`No cause list records found for "${names.join(", ")}" on ${date}.`);
      }
    } catch {
      message.error("Failed to load records for the lawyer.");
    } finally {
      setLoading(false);
    }
  }

  const courtHalls = useMemo(() => {
    const set = new Set<string>();
    for (const rec of matchedRecords) {
      set.add(rec.court_hall?.trim() || "General Court Hall");
    }
    return Array.from(set).sort();
  }, [matchedRecords]);

  const courtNames = useMemo(() => {
    const set = new Set<string>();
    for (const rec of matchedRecords) {
      set.add(rec.court_name?.trim() || "Unknown Court");
    }
    return Array.from(set).sort();
  }, [matchedRecords]);

  const districts = useMemo(() => {
    const set = new Set<string>();
    for (const rec of matchedRecords) {
      set.add(rec.district?.trim() || "Unknown District");
    }
    return Array.from(set).sort();
  }, [matchedRecords]);

  const filteredRecords = useMemo(() => {
    return matchedRecords.filter((rec) => {
      const hall = rec.court_hall?.trim() || "General Court Hall";
      const court = rec.court_name?.trim() || "Unknown Court";
      const dist = rec.district?.trim() || "Unknown District";
      const matchesHall = courtHallFilter === "ALL" || hall === courtHallFilter;
      const matchesCourt = courtNameFilter === "ALL" || court === courtNameFilter;
      const matchesDistrict = districtFilter === "ALL" || dist === districtFilter;
      return matchesHall && matchesCourt && matchesDistrict;
    });
  }, [matchedRecords, courtHallFilter, courtNameFilter, districtFilter]);

  const processMemoCount = useMemo(
    () => filteredRecords.filter((rec) => isProcessMemoStage(rec.case_stage || "")).length,
    [filteredRecords]
  );

  // Group records by Court Hall, then by Case Stage
  const groupedData: GroupedCourtHall[] = useMemo(() => {
    const map = new Map<string, Map<string, Map<string, string[]>>>();

    for (const rec of filteredRecords) {
      const hall = rec.court_hall?.trim() || "General Court Hall";
      const stage = rec.case_stage?.trim() || "General Hearing";
      const petitioner = rec.petitioner?.trim() || "-";
      const caseNumber = rec.case_number?.trim() || "Unnumbered";

      if (!map.has(hall)) {
        map.set(hall, new Map());
      }
      const stageMap = map.get(hall)!;
      if (!stageMap.has(stage)) {
        stageMap.set(stage, new Map());
      }
      const petitionerMap = stageMap.get(stage)!;
      if (!petitionerMap.has(petitioner)) {
        petitionerMap.set(petitioner, []);
      }
      petitionerMap.get(petitioner)!.push(caseNumber);
    }

    const result: GroupedCourtHall[] = [];
    for (const [courtHall, stageMap] of map.entries()) {
      const stages: GroupedCourtHall["stages"] = [];
      let total = 0;
      for (const [stage, petitionerMap] of stageMap.entries()) {
        const petitioners: { petitioner: string; cases: string[] }[] = [];
        for (const [petitioner, cases] of petitionerMap.entries()) {
          petitioners.push({ petitioner, cases });
          total += cases.length;
        }
        stages.push({ stage, petitioners });
      }
      result.push({ courtHall, stages, totalCases: total });
    }

    return result;
  }, [filteredRecords]);

  // Generate plain text formatted exactly like the requested sheet
  function getFormattedText(): string {
    const displayName = searchedLawyer || lawyerName || "Lawyer Name";
    let text = `${displayName}\n`;
    text += `Hearing Date: ${hearingDate}\n\n`;

    for (const hallGroup of groupedData) {
      text += `Court Hall: ${hallGroup.courtHall}\n\n`;
      for (const stageGroup of hallGroup.stages) {
        text += `Case Stage (${stageGroup.stage}):\n`;
        for (const petGroup of stageGroup.petitioners) {
          text += `${petGroup.petitioner}:\n${petGroup.cases.join(", ")}\n`;
        }
        text += `\n`;
      }
      text += `\n`;
    }

    return text.trim();
  }

  function handleCopyText() {
    const text = getFormattedText();
    void navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      message.success("Cause list copied to clipboard!");
      setTimeout(() => setCopied(false), 2000);
    });
  }

  function handlePrint() {
    window.print();
  }

  function handleDownloadPdf() {
    const doc = new jsPDF({ unit: "pt", format: "a4" });
    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();
    const margin = 40;
    const maxWidth = pageWidth - margin * 2;
    let y = 48;

    const ensureSpace = (needed: number) => {
      if (y + needed > pageHeight - margin) {
        doc.addPage();
        y = margin;
      }
    };

    const displayName = searchedLawyer || lawyerName || "Lawyer Name";
    doc.setFont("helvetica", "bold");
    doc.setFontSize(18);
    const titleLines = doc.splitTextToSize(displayName, maxWidth);
    doc.text(titleLines, pageWidth / 2, y, { align: "center" });
    y += titleLines.length * 22;

    doc.setFont("helvetica", "normal");
    doc.setFontSize(10);
    doc.setTextColor(100);
    doc.text(
      `Hearing Schedule • ${dayjs(hearingDate).format("dddd, MMMM D, YYYY")}`,
      pageWidth / 2,
      y,
      { align: "center" }
    );
    doc.setTextColor(0);
    y += 26;

    for (const hallGroup of groupedData) {
      ensureSpace(44);
      doc.setFont("helvetica", "bold");
      doc.setFontSize(12);
      doc.text(`Court Hall: ${hallGroup.courtHall}`, margin, y);
      doc.setFont("helvetica", "normal");
      doc.setFontSize(10);
      doc.setTextColor(100);
      doc.text(
        `${hallGroup.totalCases} ${hallGroup.totalCases === 1 ? "case" : "cases"}`,
        pageWidth - margin,
        y,
        { align: "right" }
      );
      doc.setTextColor(0);
      y += 6;
      doc.setDrawColor(15, 23, 42);
      doc.setLineWidth(1.2);
      doc.line(margin, y, pageWidth - margin, y);
      y += 16;

      for (const stageGroup of hallGroup.stages) {
        ensureSpace(32);
        doc.setFont("helvetica", "bold");
        doc.setFontSize(9.5);
        doc.setTextColor(51, 65, 85);
        doc.text(`Case Stage (${stageGroup.stage.toLowerCase()}):`, margin + 4, y);
        doc.setTextColor(0);
        y += 8;

        const innerWidth = maxWidth - 24;
        const petBlocks = stageGroup.petitioners.map((petGroup) => {
          doc.setFont("helvetica", "bold");
          doc.setFontSize(9);
          const petLines = doc.splitTextToSize(petGroup.petitioner, innerWidth);
          doc.setFont("courier", "normal");
          doc.setFontSize(9);
          const caseLines = doc.splitTextToSize(petGroup.cases.join(", "), innerWidth);
          return { petLines, caseLines };
        });

        const boxHeight =
          petBlocks.reduce(
            (sum, b) => sum + b.petLines.length * 12 + b.caseLines.length * 12 + 8,
            0
          ) + 10;

        ensureSpace(boxHeight + 8);
        doc.setFillColor(248, 250, 252);
        doc.setDrawColor(226, 232, 240);
        doc.setLineWidth(0.75);
        doc.roundedRect(margin + 4, y, maxWidth - 8, boxHeight, 5, 5, "FD");
        y += 14;

        for (const block of petBlocks) {
          doc.setFont("helvetica", "bold");
          doc.setFontSize(9);
          doc.setTextColor(15, 23, 42);
          doc.text(block.petLines, margin + 14, y);
          y += block.petLines.length * 12;

          doc.setFont("courier", "normal");
          doc.setFontSize(9);
          doc.setTextColor(30, 41, 59);
          doc.text(block.caseLines, margin + 14, y);
          y += block.caseLines.length * 12 + 8;
        }
        doc.setTextColor(0);
        y += 6;
      }
      y += 8;
    }

    const safeName = displayName.replace(/[^a-z0-9]+/gi, "_").replace(/^_|_$/g, "");
    doc.save(`${safeName || "causelist"}_${hearingDate}.pdf`);
    message.success("Cause list PDF downloaded!");
  }

  const lawyerOptions = useMemo(() => {
    const seen = new Set<string>();
    const options: { value: string; label: string }[] = [];
    for (const item of frequentLawyers) {
      const name = item.lawyer_name?.trim();
      if (name && !seen.has(name.toLowerCase())) {
        seen.add(name.toLowerCase());
        options.push({ value: name, label: `${name} (${item.total_cases})` });
      }
    }
    for (const name of [...allDateLawyers, ...availableLawyers]) {
      const clean = name?.trim();
      if (clean && !seen.has(clean.toLowerCase())) {
        seen.add(clean.toLowerCase());
        options.push({ value: clean, label: clean });
      }
    }
    return options;
  }, [frequentLawyers, allDateLawyers, availableLawyers]);

  function renderSheetContent() {
    return (
      <>
        {/* 1. Large Top Centered Lawyer Name */}
        <div className="text-center space-y-1">
          <h2 className="text-xl sm:text-3xl font-extrabold tracking-tight text-slate-900 m-0 break-words">
            {searchedLawyer}
          </h2>
          <div className="text-xs font-medium text-slate-500">
            Hearing Schedule • {dayjs(hearingDate).format("dddd, MMMM D, YYYY")}
          </div>
        </div>

        {/* 2. Court Halls and Stages */}
        <div className="space-y-7 pt-2">
          {groupedData.map((hallGroup) => (
            <div key={hallGroup.courtHall} className="space-y-3.5">
              {/* Court Hall Name Heading */}
              <div className="border-b-2 border-slate-900 pb-1.5 flex items-baseline justify-between break-after-avoid">
                <h3 className="text-base font-bold text-slate-900 m-0 tracking-tight">
                  Court Hall: {hallGroup.courtHall}
                </h3>
                <span className="text-xs font-semibold text-slate-500 font-mono">
                  {hallGroup.totalCases} {hallGroup.totalCases === 1 ? "case" : "cases"}
                </span>
              </div>

              {/* Stages and Cases */}
              <div className="space-y-3.5 pl-1">
                {hallGroup.stages.map((stageGroup) => (
                  <div key={stageGroup.stage} className="space-y-1.5 break-inside-avoid">
                    <div className="text-xs font-semibold text-slate-700 capitalize">
                      Case Stage ({stageGroup.stage.toLowerCase()}):
                    </div>
                    <div className="bg-slate-50/70 p-2.5 rounded-lg border border-slate-100 space-y-2">
                      {stageGroup.petitioners.map((petGroup) => (
                        <div key={petGroup.petitioner} className="space-y-0.5">
                          <div className="text-[11px] font-bold text-slate-900">
                            {petGroup.petitioner}
                          </div>
                          <div className="text-xs text-slate-800 leading-relaxed font-mono">
                            {petGroup.cases.join(", ")}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </>
    );
  }

  return (
    <>
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      width={step === "memo" ? 1200 : 760}
      centered
      style={{ maxWidth: "calc(100vw - 16px)" }}
      styles={{
        mask: {
          backdropFilter: "blur(10px)",
          WebkitBackdropFilter: "blur(10px)",
          backgroundColor: "rgba(241, 245, 249, 0.45)",
        },
      }}
      className="lawyer-cause-list-modal"
      title={
        <div className="flex items-center justify-between gap-2 pb-1 border-b border-slate-100 pr-7">
          <div className="flex items-center gap-2">
            {step === "memo" ? (
              <Button
                size="small"
                icon={<ArrowLeft size={14} />}
                onClick={() => setStep("list")}
                aria-label="Back to Make List"
                className="font-semibold text-xs bg-slate-900 hover:bg-slate-800 border-slate-900 text-white px-2 sm:px-2.5 h-7"
              >
                <span className="hidden sm:inline">Back to Make List</span>
              </Button>
            ) : (
              <ListFilter size={18} className="text-slate-800" />
            )}
            <span className="font-bold text-base text-slate-900">
              {step === "memo" ? "Fill Process Memo Forms (PDF)" : "Make Lawyer Cause List"}
            </span>
          </div>
        </div>
      }
    >
      {step === "memo" && searchedLawyer && filteredRecords.length > 0 ? (
        <div className="pt-2">
          <ProcessMemoStep
            lawyerName={searchedLawyer}
            hearingDate={hearingDate}
            records={filteredRecords}
            onBack={() => setStep("list")}
          />
        </div>
      ) : (
      <div className="space-y-5 pt-3">
        {/* Search & Configuration Bar */}
        <div className="bg-slate-50 border border-slate-200/80 rounded-2xl p-4 space-y-3 print:hidden">
          <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
            <div className="sm:col-span-6">
              <label className="text-[11px] font-bold uppercase tracking-wider text-slate-500 block mb-1">
                Lawyer / Advocate Name(s)
              </label>
              <div className="flex items-center gap-1.5 min-w-0">
                <Select
                  mode="tags"
                  allowClear
                  showSearch
                  autoClearSearchValue={false}
                  className="flex-1 min-w-0 text-xs"
                  placeholder="Select or type multiple lawyer names..."
                  value={selectedNames}
                  onChange={(vals: string[]) => setSelectedNames(normalizeUniqueNames(vals))}
                  options={lawyerOptions}
                  filterOption={(input, option) =>
                    (option?.value ?? "").toString().toLowerCase().includes(input.toLowerCase())
                  }
                  maxTagCount="responsive"
                />
                <Button
                  type="default"
                  icon={<Plus size={14} />}
                  onClick={() => handleAddName()}
                  title="Add name to list"
                  className="shrink-0 h-[32px] w-[32px] p-0 flex items-center justify-center"
                />
              </div>
            </div>

            <div className="sm:col-span-3">
              <label className="text-[11px] font-bold uppercase tracking-wider text-slate-500 block mb-1">
                Hearing Date
              </label>
              <DatePicker
                className="w-full text-xs"
                format="DD-MM-YYYY"
                value={dayjs(hearingDate)}
                cellRender={(current, info) => {
                  if (info.type !== "date") return info.originNode;
                  const d = dayjs(current);
                  if (!storedDateSet.has(d.format("YYYY-MM-DD"))) return info.originNode;
                  return (
                    <div className="ant-picker-cell-inner bg-emerald-50 text-emerald-700 font-semibold ring-1 ring-emerald-400/70 rounded-md">
                      {d.date()}
                    </div>
                  );
                }}
                onChange={(d) => d && setHearingDate(d.format("YYYY-MM-DD"))}
                allowClear={false}
              />
            </div>

            <div className="sm:col-span-3 flex items-center gap-2">
              <Button
                type="primary"
                icon={<Search size={14} />}
                loading={loading}
                onClick={() => {
                  const combined = normalizeUniqueNames([
                    ...selectedNames,
                    ...(lawyerName.trim() ? [lawyerName.trim()] : []),
                  ]);
                  if (combined.length > 0) {
                    setSelectedNames(combined);
                    setLawyerName("");
                  }
                  void handleGenerate(combined, hearingDate);
                }}
                className="w-full bg-slate-900 hover:bg-slate-800 text-white font-semibold text-xs h-[32px]"
              >
                Generate
              </Button>
            </div>
          </div>

          {selectedNames.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              {selectedNames.map((name) => (
                <span
                  key={name}
                  className="inline-flex items-center gap-1.5 rounded-full bg-slate-900 text-white px-3 py-1 text-xs font-medium shadow-xs"
                >
                  <span>{name}</span>
                  <button
                    type="button"
                    onClick={() => handleRemoveName(name)}
                    aria-label={`Remove ${name}`}
                    className="inline-flex items-center justify-center rounded-full text-white/75 hover:text-white hover:bg-white/15 p-0.5 transition-colors cursor-pointer"
                  >
                    <X size={12} />
                  </button>
                </span>
              ))}
            </div>
          )}

          {/* Frequent Lawyers Pill Bar with Case Counts */}
          {(frequentLawyers.length > 0 || availableLawyers.length > 0) && (
            <div className="hidden sm:block pt-2.5 border-t border-slate-200/60 space-y-2">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Frequent Lawyers
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                {frequentLawyers.length > 0
                  ? frequentLawyers.slice(0, 8).map((item) => {
                      const isSelected = selectedNames.some(
                        (n) =>
                          n.trim().toLowerCase() ===
                          item.lawyer_name.trim().toLowerCase()
                      );
                      return (
                        <button
                          key={item.lawyer_name}
                          type="button"
                          onClick={() => {
                            const next = isSelected
                              ? selectedNames.filter(
                                  (n) =>
                                    n.trim().toLowerCase() !==
                                    item.lawyer_name.trim().toLowerCase()
                                )
                              : normalizeUniqueNames([...selectedNames, item.lawyer_name]);
                            setSelectedNames(next);
                            if (next.length > 0) {
                              void handleGenerate(next, hearingDate);
                            }
                          }}
                          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold transition-all cursor-pointer border ${
                            isSelected
                              ? "bg-slate-900 text-white border-slate-900 shadow-xs"
                              : "bg-white text-slate-800 border-slate-200/90 hover:border-slate-300 hover:bg-slate-100/70"
                          }`}
                        >
                          <span>{item.lawyer_name}</span>
                          <span
                            className={`px-1.5 py-0.5 rounded-full text-[10px] font-semibold leading-none ${
                              isSelected
                                ? "bg-white/20 text-white"
                                : "bg-slate-100 text-slate-500"
                            }`}
                          >
                            {item.total_cases}
                          </span>
                        </button>
                      );
                    })
                  : availableLawyers.slice(0, 8).map((name) => (
                      <button
                        key={name}
                        type="button"
                        onClick={() => {
                          const next = normalizeUniqueNames([...selectedNames, name]);
                          setSelectedNames(next);
                          void handleGenerate(next, hearingDate);
                        }}
                        className="inline-flex items-center rounded-full bg-white hover:bg-slate-100/70 border border-slate-200/90 px-3 py-1 text-xs font-semibold text-slate-800 transition-colors cursor-pointer"
                      >
                        {name}
                      </button>
                    ))}
              </div>
            </div>
          )}
        </div>

        {/* Action bar when data is present */}
        {searchedLawyer && matchedRecords.length > 0 && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 px-1 print:hidden">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="text-xs text-slate-500">
                Found <strong className="text-slate-800">{filteredRecords.length} cases</strong> across{" "}
                <strong className="text-slate-800">{groupedData.length} court halls</strong>
              </span>
              {courtHalls.length > 0 && (
                <Select
                  size="small"
                  value={courtHallFilter}
                  onChange={setCourtHallFilter}
                  className="w-44 text-xs"
                  options={[
                    { label: "All Court Halls", value: "ALL" },
                    ...courtHalls.map((hall) => ({
                      label: hall,
                      value: hall,
                    })),
                  ]}
                />
              )}
              {courtNames.length > 0 && (
                <Select
                  size="small"
                  value={courtNameFilter}
                  onChange={setCourtNameFilter}
                  className="w-48 text-xs"
                  options={[
                    { label: "All Court Names", value: "ALL" },
                    ...courtNames.map((court) => ({
                      label: court,
                      value: court,
                    })),
                  ]}
                />
              )}
              {districts.length > 0 && (
                <Select
                  size="small"
                  value={districtFilter}
                  onChange={setDistrictFilter}
                  className="w-44 text-xs"
                  options={[
                    { label: "All Districts", value: "ALL" },
                    ...districts.map((dist) => ({
                      label: dist,
                      value: dist,
                    })),
                  ]}
                />
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="small"
                icon={copied ? <ClipboardCheck size={13} className="text-emerald-600" /> : <Clipboard size={13} />}
                onClick={handleCopyText}
                className="text-xs font-medium"
              >
                {copied ? "Copied!" : "Copy Text"}
              </Button>
              <Button
                size="small"
                icon={<Download size={13} />}
                onClick={handleDownloadPdf}
                className="text-xs font-medium"
              >
                Download PDF
              </Button>
              <Button
                size="small"
                icon={<Printer size={13} />}
                onClick={handlePrint}
                className="text-xs font-medium"
              >
                Print Sheet
              </Button>
              <Button
                type="primary"
                size="small"
                icon={<FileText size={13} />}
                onClick={() => setStep("memo")}
                disabled={processMemoCount === 0}
                className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
              >
                Fill Process Memo PDF ({processMemoCount})
              </Button>
            </div>
          </div>
        )}

        {/* Formatted Sheet: Matches the User's Reference Image Exactly */}
        {searchedLawyer && matchedRecords.length > 0 ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-8 shadow-xs space-y-6 sm:space-y-7 text-slate-900 font-sans">
            {renderSheetContent()}
          </div>
        ) : searchedLawyer && !loading ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-2">
            <div className="w-10 h-10 rounded-full bg-slate-100 text-slate-400 mx-auto flex items-center justify-center font-bold">
              <User size={18} />
            </div>
            <div className="text-sm font-semibold text-slate-800">
              No cases listed for {searchedLawyer}
            </div>
            <p className="text-xs text-slate-500 max-w-sm mx-auto">
              No hearings were indexed for this advocate on {hearingDate}. Try selecting another hearing date or double-check the spelling.
            </p>
          </div>
        ) : (
          <div className="bg-slate-50/50 rounded-2xl border border-dashed border-slate-200 p-10 text-center space-y-2">
            <div className="w-10 h-10 rounded-full bg-white text-slate-400 mx-auto flex items-center justify-center shadow-xs">
              <User size={18} />
            </div>
            <div className="text-xs font-semibold text-slate-700">
              Ready to generate cause list sheet
            </div>
            <p className="text-[11px] text-slate-400 max-w-xs mx-auto">
              Type or select an advocate name above, and click <strong>Generate</strong> to format the court hall diary slip.
            </p>
          </div>
        )}
      </div>
      )}
    </Modal>
    {hasPrintableSheet &&
      createPortal(
        <div
          id="causelist-print-root"
          className="hidden print:block text-slate-900 font-sans space-y-6"
        >
          {renderSheetContent()}
        </div>,
        document.body
      )}
    </>
  );
}
