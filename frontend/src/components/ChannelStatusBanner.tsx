import { useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Info,
  RefreshCw,
  Send,
  Upload,
  Wrench,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import type { DailySummaryResponse, FetchCauseListResponse } from "../types/causelist";
import { buildCollectionDiagnostics } from "../utils/collectionDiagnostics";

interface Props {
  data: FetchCauseListResponse | DailySummaryResponse | null;
  onRetryFetch?: () => void;
  onOpenUpload?: () => void;
  onOpenChannels?: () => void;
  publicMode?: boolean;
}

export function ChannelStatusBanner({
  data,
  onRetryFetch,
  onOpenUpload,
  onOpenChannels,
  publicMode = false,
}: Props) {
  const navigate = useNavigate();
  const [showFixGuide, setShowFixGuide] = useState(true);

  if (!data) return null;

  const diagnostics = buildCollectionDiagnostics(data);
  const hasErrors = !data.is_complete || diagnostics.some((d) => d.severity === "error");
  const hasIssues = diagnostics.length > 0;

  function triggerUpload() {
    if (onOpenUpload) {
      onOpenUpload();
    } else {
      navigate("/admin", { state: { tab: "upload" } });
    }
  }

  function triggerChannels() {
    if (onOpenChannels) {
      onOpenChannels();
    } else {
      navigate("/admin", { state: { tab: "channels" } });
    }
  }

  function triggerRetry() {
    if (onRetryFetch) {
      onRetryFetch();
    } else {
      navigate("/admin");
    }
  }

  return (
    <div className="space-y-2.5 mb-4">
      {data.is_demo_data && (
        <div className="bg-amber-50/70 border border-amber-200/80 rounded-xl px-4 py-3 flex items-start gap-3">
          <Info size={18} className="text-amber-600 shrink-0 mt-0.5" />
          <div className="text-xs text-amber-900 flex-1">
            {publicMode ? (
              <>
                <span className="font-semibold text-amber-950">Demo Mode Active:</span> Showing simulated Karnataka Judiciary cause lists.
              </>
            ) : (
              <>
                <span className="font-semibold text-amber-950">Demo Mode Active:</span> Showing simulated Karnataka Judiciary cause lists because Telegram API credentials or channels are not yet configured in <code className="bg-amber-100/70 px-1 py-0.5 rounded text-[11px] font-mono text-amber-950">backend/.env</code>.
              </>
            )}
          </div>
        </div>
      )}

      {data.is_complete && !hasIssues ? (
        <div className="bg-emerald-50/60 border border-emerald-200/80 rounded-xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <CheckCircle2 size={16} className="text-emerald-600 shrink-0" />
            <span className="text-xs font-semibold text-emerald-950">
              Collection Complete for {data.hearing_date}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-100/80 text-emerald-800">
              {data.successful_channels} With Records
            </span>
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700">
              {data.empty_channels} Genuinely Empty
            </span>
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-blue-100/80 text-blue-800">
              {data.documents_downloaded} Documents Parsed
            </span>
            {data.records_requiring_verification > 0 && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-100 text-amber-800">
                {data.records_requiring_verification} Needs Review
              </span>
            )}
          </div>
        </div>
      ) : (
        <div
          className={`rounded-xl border px-4 py-3.5 space-y-3 ${
            hasErrors
              ? "bg-rose-50/75 border-rose-200 text-rose-900"
              : "bg-amber-50/75 border-amber-200 text-amber-900"
          }`}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-2.5">
              {hasErrors ? (
                <AlertCircle size={18} className="text-rose-600 shrink-0 mt-0.5" />
              ) : (
                <AlertTriangle size={18} className="text-amber-600 shrink-0 mt-0.5" />
              )}
              <div>
                <div className="text-xs font-bold">
                  {!data.is_complete
                    ? `Incomplete Daily Collection (${data.failed_channels} channel(s) failed)`
                    : `Partial Collection Alert — ${diagnostics.length} cause list(s) had loading issues`}
                </div>
                <div className="text-[11px] opacity-90 mt-0.5">
                  {data.successful_channels} channel(s) succeeded, {data.documents_downloaded} documents parsed for {data.hearing_date}. Review the alerts below to fix any missing court halls or channels.
                </div>
              </div>
            </div>

            {!publicMode && (
              <div className="flex items-center gap-2">
                <button
                  onClick={triggerRetry}
                  className="inline-flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-slate-800 hover:bg-slate-50 cursor-pointer"
                >
                  <RefreshCw size={12} />
                  Retry Fetch
                </button>
                <button
                  onClick={triggerUpload}
                  className="inline-flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-slate-800 hover:bg-slate-50 cursor-pointer"
                >
                  <Upload size={12} />
                  Manual Upload
                </button>
                <button
                  onClick={() => setShowFixGuide((v) => !v)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg bg-transparent border-0 text-slate-700 hover:bg-black/5 cursor-pointer"
                >
                  {showFixGuide ? "Hide Details" : "How to Fix"}
                  {showFixGuide ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                </button>
              </div>
            )}
          </div>

          {!publicMode && showFixGuide && diagnostics.length > 0 && (
            <div className="space-y-2 pt-1">
              {diagnostics.map((d) => (
                <div
                  key={d.id}
                  className="bg-white/90 border border-slate-200/80 rounded-lg p-3 text-xs text-slate-800 space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-slate-900 flex items-center gap-1.5">
                      <Wrench size={13} className={d.severity === "error" ? "text-rose-600" : "text-amber-600"} />
                      {d.title}
                    </span>
                    <div className="flex items-center gap-2">
                      {d.url && (
                        <a
                          href={d.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:underline"
                        >
                          Open Link <ExternalLink size={11} />
                        </a>
                      )}
                      {!publicMode && d.recommendedAction === "channels" && (
                        <button
                          onClick={triggerChannels}
                          className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 px-2 py-0.5 rounded border-0 cursor-pointer"
                        >
                          <Send size={11} /> Check Channels
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="text-[11px] text-slate-500 font-mono break-all">
                    {d.rawMessage}
                  </div>
                  <div className="text-[11px] text-slate-700">
                    <span className="font-semibold">Why:</span> {d.cause}
                  </div>
                  <ul className="m-0 pl-4 text-[11px] text-slate-700 space-y-0.5 list-disc">
                    {d.fixSteps.map((step, idx) => (
                      <li key={idx}>{step}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
