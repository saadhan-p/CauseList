import { useEffect, useState } from "react";
import {
  Button,
  Checkbox,
  DatePicker,
  Select,
  TimePicker,
  message,
} from "antd";
import dayjs from "dayjs";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  CloudDownload,
  Play,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import {
  getEcourtsAutoSync,
  getEcourtsSyncBoards,
  runEcourtsAutoSyncNow,
  updateEcourtsAutoSync,
} from "../services/api";
import type {
  CollectionSource,
  EcourtsAutoSyncStatus,
  EcourtsComplexInfo,
  EcourtsSyncBoardsResponse,
} from "../types/causelist";

interface Props {
  selectedDate: string;
  onDateChange: (date: string) => void;
  complexes: EcourtsComplexInfo[];
  collectionSource: CollectionSource;
  onCollectionSourceChange: (src: CollectionSource) => void;
  complexKey: string;
  onComplexKeyChange: (key: string) => void;
  fullScan: boolean;
  onFullScanChange: (val: boolean) => void;
  resume: boolean;
  onResumeChange: (val: boolean) => void;
  loadingFetch: boolean;
  refreshSignal: number;
  onStartFetch: () => void;
  onRetryFailed: () => void;
  onViewErrors?: () => void;
  onAutoSyncCompleted: (targetDateIso?: string) => void;
}

function formatIstDisplay(hhmm: string): string {
  const parsed = dayjs(`2026-01-01 ${hhmm}`, "YYYY-MM-DD HH:mm");
  return parsed.isValid() ? parsed.format("h:mm A") : hhmm;
}

function formatNextRun(isoStr?: string | null): string {
  if (!isoStr) return "Not scheduled";
  const m = isoStr.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (!m) return isoStr;
  const [, yyyy, mm, dd, hh, min] = m;
  const parsed = dayjs(`${yyyy}-${mm}-${dd} ${hh}:${min}`, "YYYY-MM-DD HH:mm");
  const time12 = parsed.isValid() ? parsed.format("h:mm A") : `${hh}:${min}`;
  return `${dd}-${mm}-${yyyy} at ${time12} IST (${hh}:${min})`;
}

function toIsoDateFromEc(ecDate?: string | null): string | undefined {
  if (!ecDate) return undefined;
  const m = ecDate.match(/^(\d{2})-(\d{2})-(\d{4})$/);
  if (!m) return undefined;
  return `${m[3]}-${m[2]}-${m[1]}`;
}

export function EcourtsSyncPanel({
  selectedDate,
  onDateChange,
  complexes,
  collectionSource,
  onCollectionSourceChange,
  complexKey,
  onComplexKeyChange,
  fullScan,
  onFullScanChange,
  resume,
  onResumeChange,
  loadingFetch,
  refreshSignal,
  onStartFetch,
  onRetryFailed,
  onViewErrors,
  onAutoSyncCompleted,
}: Props) {
  const [boardProgress, setBoardProgress] = useState<EcourtsSyncBoardsResponse | null>(null);
  const [loadingBoards, setLoadingBoards] = useState(false);

  const [autoSync, setAutoSync] = useState<EcourtsAutoSyncStatus | null>(null);
  const [autoEnabled, setAutoEnabled] = useState(true);
  const [scheduleMode, setScheduleMode] = useState<"daily" | "exact">("daily");
  const [runTimeIst, setRunTimeIst] = useState("17:00");
  const [twoSessionsEnabled, setTwoSessionsEnabled] = useState(true);
  const [morningTimeIst, setMorningTimeIst] = useState("11:00");
  const [eveningTimeIst, setEveningTimeIst] = useState("17:00");
  const [runDate, setRunDate] = useState<string>("");
  const [targetDay, setTargetDay] = useState<"auto" | "today" | "tomorrow" | "custom">("tomorrow");
  const [customTargetDate, setCustomTargetDate] = useState<string>("");
  const [autoComplexKey, setAutoComplexKey] = useState<string>("all");
  const [autoFullScan, setAutoFullScan] = useState<boolean>(false);
  const [autoRetryEnabled, setAutoRetryEnabled] = useState<boolean>(true);
  const [retryDelayMinutes, setRetryDelayMinutes] = useState<number>(30);
  const [savingAuto, setSavingAuto] = useState(false);
  const [runningNow, setRunningNow] = useState(false);

  async function loadBoards() {
    setLoadingBoards(true);
    try {
      const res = await getEcourtsSyncBoards(selectedDate, complexKey);
      setBoardProgress(res);
    } catch {
      setBoardProgress(null);
    } finally {
      setLoadingBoards(false);
    }
  }

  function applyAutoSyncState(cfg: EcourtsAutoSyncStatus) {
    setAutoSync(cfg);
    setAutoEnabled(Boolean(cfg.enabled));
    setScheduleMode(cfg.run_date ? "exact" : "daily");
    const parts = String(cfg.run_time_ist || "17:00")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (parts.length >= 2) {
      setTwoSessionsEnabled(true);
      setMorningTimeIst(parts[0]);
      setEveningTimeIst(parts[1]);
      setRunTimeIst(`${parts[0]},${parts[1]}`);
    } else {
      setTwoSessionsEnabled(false);
      setMorningTimeIst("11:00");
      setEveningTimeIst(parts[0] || "17:00");
      setRunTimeIst(parts[0] || "17:00");
    }
    setRunDate(toIsoDateFromEc(cfg.run_date) || dayjs().format("YYYY-MM-DD"));
    setTargetDay(cfg.target_day || "tomorrow");
    setCustomTargetDate(toIsoDateFromEc(cfg.target_date) || dayjs().add(1, "day").format("YYYY-MM-DD"));
    setAutoComplexKey(cfg.complex_key || "all");
    setAutoFullScan(Boolean(cfg.full_scan));
    setAutoRetryEnabled(cfg.auto_retry_enabled ?? true);
    setRetryDelayMinutes(cfg.retry_delay_minutes || 30);
  }

  async function loadAutoSync() {
    try {
      const cfg = await getEcourtsAutoSync();
      applyAutoSyncState(cfg);
    } catch {
      // ignore if unauthenticated
    }
  }

  useEffect(() => {
    void loadBoards();
  }, [selectedDate, complexKey, refreshSignal]);

  useEffect(() => {
    void loadAutoSync();
  }, [refreshSignal]);

  const activeJobStatus = autoSync?.active_job?.status;
  useEffect(() => {
    if (activeJobStatus !== "queued" && activeJobStatus !== "running") return;
    const timer = window.setInterval(async () => {
      try {
        const cfg = await getEcourtsAutoSync();
        setAutoSync(cfg);
        if (cfg.active_job?.status !== "queued" && cfg.active_job?.status !== "running") {
          window.clearInterval(timer);
          void loadBoards();
          onAutoSyncCompleted(toIsoDateFromEc(cfg.active_job?.target_date));
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [activeJobStatus]);

  async function handleSaveSchedule() {
    setSavingAuto(true);
    try {
      const combinedRunTime = twoSessionsEnabled
        ? `${morningTimeIst},${eveningTimeIst}`
        : eveningTimeIst || runTimeIst;
      const updated = await updateEcourtsAutoSync({
        enabled: autoEnabled,
        run_time_ist: combinedRunTime,
        complex_key: autoComplexKey,
        full_scan: autoFullScan,
        target_day: targetDay,
        run_date: scheduleMode === "exact" ? runDate : "",
        target_date: targetDay === "custom" ? customTargetDate : "",
        auto_retry_enabled: autoRetryEnabled,
        retry_delay_minutes: retryDelayMinutes,
      });
      applyAutoSyncState(updated);
      message.success(
        `Auto-Fetch saved (${formatIstDisplay(updated.run_time_ist)} IST • ${
          updated.target_day === "tomorrow" ? "Next Day / D-1" : updated.target_day
        })`
      );
    } catch (err: any) {
      message.error(err?.response?.data?.detail || "Failed to save Auto-Fetch schedule");
    } finally {
      setSavingAuto(false);
    }
  }

  async function handleRunNow() {
    setRunningNow(true);
    try {
      const res = await runEcourtsAutoSyncNow();
      setAutoSync(res.config);
      message.success(`Started auto-sync for ${res.job.target_date}`);
    } catch (err: any) {
      message.error(err?.response?.data?.detail || "Could not start Auto-Fetch now");
    } finally {
      setRunningNow(false);
    }
  }

  const ecDateLabel = dayjs(selectedDate).isValid()
    ? dayjs(selectedDate).format("DD-MM-YYYY")
    : selectedDate;
  const activeJob = autoSync?.active_job;
  const isAutoRunning = activeJob?.status === "queued" || activeJob?.status === "running";

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
      {/* Left Card: Sequential Data Fetch */}
      <div className="xl:col-span-7 bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs flex flex-col gap-4 self-start">
        <div className="space-y-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 m-0">Sequential Data Fetch</h3>
            <p className="text-xs text-slate-500 m-0 mt-0.5">
              Pulls eCourts boards sequentially and saves checkpoints after each court board (with Telegram backup option).
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
                Target Date
              </label>
              <DatePicker
                className="w-full text-xs"
                format="DD/MM/YYYY"
                value={dayjs(selectedDate)}
                onChange={(d) => d && onDateChange(d.format("YYYY-MM-DD"))}
                allowClear={false}
              />
            </div>

            <div>
              <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
                Complex Scope
              </label>
              <Select
                className="w-full text-xs"
                value={complexKey}
                onChange={onComplexKeyChange}
                disabled={collectionSource === "telegram"}
                options={[
                  { label: "All 6 Complexes (Sequential)", value: "all" },
                  ...complexes.map((c) => ({
                    label: `${c.short_name} (${c.complex_code})`,
                    value: c.key,
                  })),
                ]}
              />
            </div>

            <div>
              <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
                Source Engine
              </label>
              <Select
                className="w-full text-xs"
                value={collectionSource}
                onChange={(v: CollectionSource) => onCollectionSourceChange(v)}
                options={[
                  { label: "Auto (eCourts → Telegram)", value: "auto" },
                  { label: "eCourts Web Only", value: "ecourts" },
                  { label: "Merge Both (eCourts + TG)", value: "both" },
                  { label: "Telegram Backup Only", value: "telegram" },
                ]}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="flex items-start gap-2.5 bg-slate-50/80 border border-slate-200/70 rounded-xl px-3.5 py-2.5 cursor-pointer">
              <Checkbox
                checked={resume}
                onChange={(e) => onResumeChange(e.target.checked)}
                className="mt-0.5"
              />
              <span className="text-xs text-slate-700 leading-snug">
                <strong className="text-slate-900">Resume Checkpoints</strong> — Skip already saved boards.
              </span>
            </label>

            <label className="flex items-start gap-2.5 bg-slate-50/80 border border-slate-200/70 rounded-xl px-3.5 py-2.5 cursor-pointer">
              <Checkbox
                checked={fullScan}
                onChange={(e) => onFullScanChange(e.target.checked)}
                className="mt-0.5"
              />
              <span className="text-xs text-slate-700 leading-snug">
                <strong className="text-slate-900">Full Board Scan</strong> — Probe all court benches.
              </span>
            </label>
          </div>

          {/* Checkpoints Grid */}
          <div className="bg-slate-50/60 border border-slate-200/80 rounded-xl p-3.5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-slate-900">
                  Checkpoints ({ecDateLabel})
                </span>
                <button
                  type="button"
                  onClick={() => void loadBoards()}
                  className="p-1 rounded hover:bg-slate-200/60 text-slate-500 border-0 bg-transparent cursor-pointer"
                  title="Refresh checkpoints"
                >
                  <RefreshCw size={12} className={loadingBoards ? "animate-spin" : ""} />
                </button>
              </div>
              <div className="text-[11px] font-mono text-slate-500">
                {boardProgress
                  ? `${boardProgress.done}/${boardProgress.total} boards • ${boardProgress.rows_synced.toLocaleString()} rows`
                  : "0/0 boards • 0 rows"}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {(boardProgress?.by_complex || complexes.map((c) => ({
                key: c.key,
                short_name: c.short_name,
                total: 0,
                done: 0,
                pending: 0,
                failed: 0,
                rows_synced: 0,
              }))).map((b) => {
                const isDone = b.total > 0 && b.done === b.total && b.failed === 0;
                const hasFailed = b.failed > 0;
                return (
                  <div
                    key={b.key}
                    className="bg-white border border-slate-200/80 rounded-xl p-2.5 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="text-xs font-semibold text-slate-900 truncate">
                        {b.short_name}
                      </span>
                      {isDone ? (
                        <CheckCircle2 size={14} className="text-emerald-600 shrink-0" />
                      ) : hasFailed ? (
                        <AlertTriangle size={14} className="text-amber-500 shrink-0" />
                      ) : (
                        <Clock size={13} className="text-slate-300 shrink-0" />
                      )}
                    </div>
                    <div className="flex items-center justify-between text-[11px] font-mono">
                      <span className="text-slate-400">
                        {b.done}/{b.total}
                        {b.failed > 0 ? ` (${b.failed} err)` : ""}
                      </span>
                      <span className="font-semibold text-slate-800">
                        {b.rows_synced.toLocaleString()}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          {boardProgress && boardProgress.failed > 0 && (
            <>
              {onViewErrors && (
                <Button
                  size="small"
                  onClick={onViewErrors}
                  className="text-xs font-medium border-rose-200 text-rose-700 bg-rose-50 hover:bg-rose-100"
                >
                  View Errors ({boardProgress.failed})
                </Button>
              )}
              <Button
                icon={<RotateCcw size={13} />}
                loading={loadingFetch}
                onClick={onRetryFailed}
                className="text-xs font-medium border-amber-300 text-amber-800 bg-amber-50 hover:bg-amber-100"
              >
                Retry Failed ({boardProgress.failed})
              </Button>
            </>
          )}
          <Button
            type="primary"
            icon={<CloudDownload size={14} />}
            loading={loadingFetch}
            onClick={onStartFetch}
            className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold px-4 h-[34px]"
          >
            Fetch / Resume
          </Button>
        </div>
      </div>

      {/* Right Card: Auto-Fetch Everyday (IST) */}
      <div className="xl:col-span-5 bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs flex flex-col justify-between space-y-4">
        <div className="space-y-3.5">
          <div>
            <h3 className="text-sm font-bold text-slate-900 m-0">Auto-Fetch Everyday (IST)</h3>
            <p className="text-xs text-slate-500 m-0 mt-0.5">
              Runs 2x daily (11 AM &amp; 5 PM IST), skips court holidays, and checks DB before fetching.
            </p>
          </div>

          <label className="flex items-center justify-between bg-slate-50/80 border border-slate-200/70 rounded-xl px-3.5 py-2.5 cursor-pointer">
            <div>
              <div className="text-xs font-bold text-slate-900">Enable Auto-Fetch</div>
              <div className="text-[11px] text-slate-500">
                Active while FastAPI backend runs
              </div>
            </div>
            <Checkbox
              checked={autoEnabled}
              onChange={(e) => setAutoEnabled(e.target.checked)}
            />
          </label>

          <div>
            <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
              Schedule Mode
            </label>
            <div className="grid grid-cols-2 gap-1 bg-slate-100 p-1 rounded-xl border border-slate-200/60">
              <button
                type="button"
                onClick={() => setScheduleMode("daily")}
                className={`py-1.5 px-2 rounded-lg text-xs font-semibold transition-all border-0 cursor-pointer ${
                  scheduleMode === "daily"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "bg-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                Every Day (Daily)
              </button>
              <button
                type="button"
                onClick={() => setScheduleMode("exact")}
                className={`py-1.5 px-2 rounded-lg text-xs font-semibold transition-all border-0 cursor-pointer ${
                  scheduleMode === "exact"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "bg-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                Exact Calendar & Time
              </button>
            </div>
          </div>

          <div className={scheduleMode === "exact" ? "grid grid-cols-2 gap-2.5" : ""}>
            {scheduleMode === "exact" && (
              <div>
                <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
                  Run Date (IST)
                </label>
                <DatePicker
                  className="w-full text-xs"
                  format="DD/MM/YYYY"
                  value={runDate ? dayjs(runDate) : dayjs()}
                  onChange={(d) => d && setRunDate(d.format("YYYY-MM-DD"))}
                  allowClear={false}
                />
              </div>
            )}

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Run Time (IST)
                </label>
                <label className="flex items-center gap-1.5 text-[10px] font-semibold text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={twoSessionsEnabled}
                    onChange={(e) => setTwoSessionsEnabled(e.target.checked)}
                    className="rounded border-slate-300"
                  />
                  2x Daily (11 AM &amp; 5 PM)
                </label>
              </div>
              {twoSessionsEnabled ? (
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <div className="text-[10px] text-slate-400 mb-0.5">Morning</div>
                    <TimePicker
                      className="w-full text-xs"
                      use12Hours
                      format="hh:mm A"
                      allowClear={false}
                      value={dayjs(`2026-01-01 ${morningTimeIst}`, "YYYY-MM-DD HH:mm")}
                      onChange={(t) => {
                        if (t) setMorningTimeIst(t.format("HH:mm"));
                      }}
                    />
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-400 mb-0.5">Evening</div>
                    <TimePicker
                      className="w-full text-xs"
                      use12Hours
                      format="hh:mm A"
                      allowClear={false}
                      value={dayjs(`2026-01-01 ${eveningTimeIst}`, "YYYY-MM-DD HH:mm")}
                      onChange={(t) => {
                        if (t) setEveningTimeIst(t.format("HH:mm"));
                      }}
                    />
                  </div>
                </div>
              ) : (
                <TimePicker
                  className="w-full text-xs"
                  use12Hours
                  format="hh:mm A"
                  allowClear={false}
                  value={dayjs(`2026-01-01 ${eveningTimeIst}`, "YYYY-MM-DD HH:mm")}
                  onChange={(t) => {
                    if (t) {
                      const val = t.format("HH:mm");
                      setEveningTimeIst(val);
                      setRunTimeIst(val);
                    }
                  }}
                />
              )}
              <div className="text-[10px] text-slate-400 mt-1">
                {twoSessionsEnabled
                  ? `Sessions: ${formatIstDisplay(morningTimeIst)} & ${formatIstDisplay(eveningTimeIst)} IST • skips if DB already has data`
                  : `Selected: ${formatIstDisplay(eveningTimeIst)} IST • skips if DB already has data`}
              </div>
            </div>
          </div>

          <div>
            <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
              Cause List Target Date
            </label>
            <Select
              className="w-full text-xs"
              value={targetDay}
              onChange={(v) => setTargetDay(v)}
              options={[
                { label: "Next Day (Tomorrow — runs D-1)", value: "tomorrow" },
                { label: "Same Day (Today)", value: "today" },
                { label: "Auto (Today < 4 PM, Tomorrow >= 4 PM)", value: "auto" },
                { label: "Specific Custom Date", value: "custom" },
              ]}
            />
            {targetDay === "custom" && (
              <DatePicker
                className="w-full text-xs mt-2"
                format="DD/MM/YYYY"
                value={customTargetDate ? dayjs(customTargetDate) : dayjs().add(1, "day")}
                onChange={(d) => d && setCustomTargetDate(d.format("YYYY-MM-DD"))}
                allowClear={false}
              />
            )}
          </div>

          <div>
            <label className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
              Complex Scope
            </label>
            <Select
              className="w-full text-xs"
              value={autoComplexKey}
              onChange={setAutoComplexKey}
              options={[
                { label: "All 6 Complexes", value: "all" },
                ...complexes.map((c) => ({
                  label: `${c.short_name} — ${c.name}`,
                  value: c.key,
                })),
              ]}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <Checkbox
              checked={autoFullScan}
              onChange={(e) => setAutoFullScan(e.target.checked)}
            >
              <span className="text-xs text-slate-700">Run Full Board Scan daily</span>
            </Checkbox>

            <div className="flex items-center gap-2">
              <Checkbox
                checked={autoRetryEnabled}
                onChange={(e) => setAutoRetryEnabled(e.target.checked)}
              >
                <span className="text-xs text-slate-700">Auto-retry errors after</span>
              </Checkbox>
              <Select
                size="small"
                disabled={!autoRetryEnabled}
                value={retryDelayMinutes}
                onChange={(val: number) => setRetryDelayMinutes(val)}
                className="w-24 text-xs"
                options={[
                  { label: "15 min", value: 15 },
                  { label: "30 min", value: 30 },
                  { label: "45 min", value: 45 },
                  { label: "60 min", value: 60 },
                ]}
              />
            </div>
          </div>

          {/* Status Summary */}
          <div className="bg-slate-50/80 border border-slate-200/70 rounded-xl p-3 space-y-1 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500">Next Run:</span>
              <span className="font-mono font-semibold text-slate-900">
                {autoEnabled ? formatNextRun(autoSync?.next_run_at) : "Paused"}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500">Fetches Cause List For:</span>
              <span className="font-mono font-semibold text-slate-900">
                {autoSync?.next_target_date || "--"}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500">Last Run:</span>
              <span className="font-mono text-slate-700">
                {isAutoRunning && activeJob
                  ? `running • ${activeJob.current_complex || ""} (${activeJob.completed_boards}/${activeJob.total_boards}) • ${activeJob.rows_synced} rows`
                  : autoSync?.last_status
                  ? `${autoSync.last_status} • ${(autoSync.last_rows_synced ?? 0).toLocaleString()} rows`
                  : "Never run"}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500">Auto-Retry Check:</span>
              <span className="font-mono text-slate-700">
                {!autoRetryEnabled
                  ? "Disabled"
                  : autoSync?.pending_retry_at
                  ? `Scheduled ${formatNextRun(autoSync.pending_retry_at)} (${autoSync.pending_retry_target_date})`
                  : autoSync?.last_retry_status || "Checks automatically if errors occur"}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between gap-2 pt-1">
          <Button
            icon={<Play size={13} />}
            loading={runningNow || isAutoRunning}
            onClick={handleRunNow}
            className="text-xs font-medium border-slate-200 text-slate-700"
          >
            Run Now
          </Button>
          <Button
            type="primary"
            icon={<Clock size={13} />}
            loading={savingAuto}
            onClick={handleSaveSchedule}
            className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold px-4"
          >
            Save Schedule
          </Button>
        </div>
      </div>
    </div>
  );
}
