import { Descriptions, Modal, Tag, Typography } from "antd";
import type { CauseListRecord } from "../types/causelist";

interface Props {
  record: CauseListRecord | null;
  onClose: () => void;
}

export function CaseDetailModal({ record, onClose }: Props) {
  return (
    <Modal
      open={Boolean(record)}
      onCancel={onClose}
      footer={null}
      width={720}
      title={record ? `Case Details — ${record.case_number || "Unnumbered"}` : "Case Details"}
    >
      {record && (
        <div className="space-y-4">
          {record.needs_verification && (
            <Tag color="orange" className="text-sm py-1 px-2">
              Manual Verification Required: {record.verification_reason || "Incomplete fields"}
            </Tag>
          )}
          <Descriptions bordered column={2} size="small">
            <Descriptions.Item label="Hearing Date">{record.hearing_date || "-"}</Descriptions.Item>
            <Descriptions.Item label="Case Stage">
              <Tag color="blue">{record.case_stage || "N/A"}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="District">{record.district || "-"}</Descriptions.Item>
            <Descriptions.Item label="Court Hall">
              <Tag color="geekblue">{record.court_hall || "-"}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Court Name" span={2}>
              {record.court_name || "-"}
            </Descriptions.Item>
            <Descriptions.Item label="Judge" span={2}>
              {record.judge_name || "-"}
            </Descriptions.Item>
            <Descriptions.Item label="Petitioner">{record.petitioner || "-"}</Descriptions.Item>
            <Descriptions.Item label="Respondent">{record.respondent || "-"}</Descriptions.Item>
            <Descriptions.Item label="Advocate / Lawyer" span={2}>
              <Typography.Text strong>{record.lawyer_name || "-"}</Typography.Text>
            </Descriptions.Item>
            <Descriptions.Item label="Telegram Sources" span={2}>
              <div className="space-y-1">
                {record.source_references.length > 0 ? (
                  record.source_references.map((ref, idx) => (
                    <div key={idx} className="text-xs">
                      <Tag>{ref.telegram_channel}</Tag> Msg #{ref.source_message_id}
                      {ref.file_name ? ` (${ref.file_name})` : ""}
                    </div>
                  ))
                ) : (
                  <span className="text-xs">
                    {record.telegram_channel} (#{record.source_message_id})
                  </span>
                )}
              </div>
            </Descriptions.Item>
          </Descriptions>
        </div>
      )}
    </Modal>
  );
}

