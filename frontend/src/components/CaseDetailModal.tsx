import { Modal, Tag } from "antd";
import { AlertCircle, Calendar, MapPin, User, Scale, FileText } from "lucide-react";
import type { CauseListRecord } from "../types/causelist";

interface Props {
  record: CauseListRecord | null;
  onClose: () => void;
}

export function CaseDetailModal({ record, onClose }: Props) {
  if (!record) return null;

  return (
    <Modal
      open={Boolean(record)}
      onCancel={onClose}
      footer={null}
      width={640}
      centered
      className="custom-case-modal"
      title={
        <div className="flex items-center gap-2 pt-1 pb-2">
          <div className="w-8 h-8 rounded-lg bg-slate-100 flex items-center justify-center text-slate-700">
            <Scale size={16} />
          </div>
          <div>
            <div className="text-base font-semibold text-slate-900 leading-tight">
              {record.case_number || "Unnumbered Matter"}
            </div>
            <div className="text-xs text-slate-500 font-normal mt-0.5">
              {record.court_name || "Karnataka Judiciary"} • Court Hall {record.court_hall || "-"}
            </div>
          </div>
        </div>
      }
    >
      <div className="space-y-4 pt-1">
        {record.needs_verification && (
          <div className="bg-amber-50/80 border border-amber-200/80 rounded-xl px-3.5 py-2.5 flex items-start gap-2.5 text-xs text-amber-900">
            <AlertCircle size={16} className="text-amber-600 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold text-amber-950">Manual Verification Required:</span>{" "}
              {record.verification_reason || "Incomplete fields or OCR ambiguity"}
            </div>
          </div>
        )}

        {/* Quick status pill row */}
        <div className="flex flex-wrap gap-2 items-center text-xs pb-1">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-100 text-slate-700 font-medium">
            <Calendar size={13} className="text-slate-500" />
            {record.hearing_date || "Date Not Set"}
          </span>
          {record.case_stage && (
            <span className="inline-flex items-center px-2.5 py-1 rounded-md bg-blue-50 text-blue-700 font-medium border border-blue-100">
              {record.case_stage}
            </span>
          )}
          {record.district && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-100 text-slate-700 font-medium">
              <MapPin size={13} className="text-slate-500" />
              {record.district}
            </span>
          )}
        </div>

        {/* Parties Box */}
        <div className="bg-slate-50/80 rounded-xl border border-slate-200/80 p-3.5 space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Litigants / Parties
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="bg-white p-2.5 rounded-lg border border-slate-200/60">
              <span className="text-slate-400 block text-[10px] uppercase font-semibold">Petitioner / Appellant</span>
              <span className="font-medium text-slate-800 text-sm mt-0.5 block">
                {record.petitioner || "Not Specified"}
              </span>
            </div>
            <div className="bg-white p-2.5 rounded-lg border border-slate-200/60">
              <span className="text-slate-400 block text-[10px] uppercase font-semibold">Respondent</span>
              <span className="font-medium text-slate-800 text-sm mt-0.5 block">
                {record.respondent || "Not Specified"}
              </span>
            </div>
          </div>
        </div>

        {/* Advocate & Judge Details */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div className="border border-slate-200/80 rounded-xl p-3">
            <div className="flex items-center gap-1.5 text-slate-400 text-[11px] font-semibold uppercase mb-1">
              <User size={13} /> Advocate / Lawyer
            </div>
            <div className="font-semibold text-slate-900 text-sm">
              {record.lawyer_name || "-"}
            </div>
          </div>
          <div className="border border-slate-200/80 rounded-xl p-3">
            <div className="flex items-center gap-1.5 text-slate-400 text-[11px] font-semibold uppercase mb-1">
              <Scale size={13} /> Presiding Judge
            </div>
            <div className="font-semibold text-slate-900 text-sm">
              {record.judge_name || "Hon'ble Court"}
            </div>
          </div>
        </div>

        {/* Telegram Sources */}
        <div className="border border-slate-200/80 rounded-xl p-3.5 space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between">
            <span className="flex items-center gap-1.5">
              <FileText size={13} /> Extraction Provenance
            </span>
            <span className="text-slate-400 font-normal">
              {record.source_references.length} source reference(s)
            </span>
          </div>

          <div className="space-y-1.5 pt-1">
            {record.source_references && record.source_references.length > 0 ? (
              record.source_references.map((ref, idx) => (
                <div
                  key={idx}
                  className="bg-slate-50/70 rounded-lg px-2.5 py-1.5 flex items-center justify-between text-xs border border-slate-100"
                >
                  <span className="font-medium text-slate-700">{ref.telegram_channel}</span>
                  <div className="flex items-center gap-2 text-slate-500">
                    {ref.file_name && (
                      <span className="text-[11px] text-slate-400 truncate max-w-[180px]">
                        {ref.file_name}
                      </span>
                    )}
                    <Tag className="m-0 text-[10px]">Msg #{ref.source_message_id}</Tag>
                  </div>
                </div>
              ))
            ) : (
              <div className="text-xs text-slate-500">
                Channel: <span className="font-medium text-slate-700">{record.telegram_channel}</span> (Msg #{record.source_message_id})
              </div>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
}
