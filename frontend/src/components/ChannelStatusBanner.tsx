import { AlertCircle, CheckCircle2, Info, AlertTriangle } from "lucide-react";
import type { DailySummaryResponse, FetchCauseListResponse } from "../types/causelist";

interface Props {
  data: FetchCauseListResponse | DailySummaryResponse | null;
}

export function ChannelStatusBanner({ data }: Props) {
  if (!data) return null;

  return (
    <div className="space-y-2 mb-4">
      {data.is_demo_data && (
        <div className="bg-amber-50/70 border border-amber-200/80 rounded-xl px-4 py-3 flex items-start gap-3">
          <Info size={18} className="text-amber-600 shrink-0 mt-0.5" />
          <div className="text-xs text-amber-900 flex-1">
            <span className="font-semibold text-amber-950">Demo Mode Active:</span> Showing simulated Karnataka Judiciary cause lists because Telegram API credentials or channels are not yet configured in <code className="bg-amber-100/70 px-1 py-0.5 rounded text-[11px] font-mono text-amber-950">backend/.env</code>.
          </div>
        </div>
      )}

      {!data.is_complete ? (
        <div className="bg-rose-50/70 border border-rose-200/80 rounded-xl px-4 py-3 flex items-start gap-3">
          <AlertCircle size={18} className="text-rose-600 shrink-0 mt-0.5" />
          <div className="text-xs text-rose-900 flex-1">
            <div className="font-semibold text-rose-950">
              Incomplete Daily Collection ({data.failed_channels} channel(s) failed)
            </div>
            <div className="text-rose-800 mt-0.5">
              Some Telegram channels failed to provide data for {data.hearing_date}. Do not treat this list as an exhaustive judicial record.
            </div>
            {data.warnings.length > 0 && (
              <ul className="mt-1 list-disc pl-4 text-rose-700 space-y-0.5">
                {data.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : (
        <div className="bg-emerald-50/60 border border-emerald-200/80 rounded-xl px-4 py-2.5 flex items-center justify-between gap-3">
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
      )}

      {data.warnings.length > 0 && data.is_complete && (
        <div className="bg-amber-50/50 border border-amber-200/60 rounded-xl px-4 py-2 flex items-start gap-2.5">
          <AlertTriangle size={15} className="text-amber-600 shrink-0 mt-0.5" />
          <div className="text-[11px] text-amber-800 flex-1">
            <span className="font-medium text-amber-900">Collection Notes:</span>{" "}
            {data.warnings.slice(0, 3).join(" • ")}
            {data.warnings.length > 3 && ` (+${data.warnings.length - 3} more)`}
          </div>
        </div>
      )}
    </div>
  );
}
