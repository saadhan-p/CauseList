import { Alert, Space, Tag } from "antd";
import type { DailySummaryResponse, FetchCauseListResponse } from "../types/causelist";

interface Props {
  data: FetchCauseListResponse | DailySummaryResponse | null;
}

export function ChannelStatusBanner({ data }: Props) {
  if (!data) return null;

  return (
    <Space direction="vertical" className="w-full" size="small">
      {data.is_demo_data && (
        <Alert
          type="info"
          showIcon
          message="Demo Mode Active"
          description="Showing sample Karnataka Judiciary cause lists because Telegram API credentials or channels are not yet configured in backend/.env."
        />
      )}

      {!data.is_complete ? (
        <Alert
          type="error"
          showIcon
          message={`Incomplete Daily Collection (${data.failed_channels} channel(s) failed)`}
          description={
            <div>
              <div>
                Some Telegram channels failed to provide data for {data.hearing_date}. Do not treat this list as complete.
              </div>
              {data.warnings.length > 0 && (
                <ul className="mt-1 list-disc pl-5 text-xs">
                  {data.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              )}
            </div>
          }
        />
      ) : (
        <Alert
          type="success"
          showIcon
          message={`Collection Complete for ${data.hearing_date}`}
          description={
            <Space wrap>
              <Tag color="green">{data.successful_channels} With Records</Tag>
              <Tag color="default">{data.empty_channels} Genuinely Empty</Tag>
              <Tag color="blue">{data.documents_downloaded} Documents Downloaded</Tag>
              {data.records_requiring_verification > 0 && (
                <Tag color="orange">
                  {data.records_requiring_verification} Need Manual Verification
                </Tag>
              )}
            </Space>
          }
        />
      )}
      {data.warnings.length > 0 && data.is_complete && (
        <Alert
          type="warning"
          showIcon
          message="Collection Warnings"
          description={
            <ul className="m-0 list-disc pl-5 text-xs">
              {data.warnings.slice(0, 10).map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          }
        />
      )}
    </Space>
  );
}

