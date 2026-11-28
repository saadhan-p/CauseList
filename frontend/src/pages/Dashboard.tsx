import { useEffect, useState } from "react";
import {
  Button,
  Card,
  Col,
  DatePicker,
  Form,
  Input,
  Modal,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Upload,
  message,
} from "antd";
import dayjs from "dayjs";
import { Plus, RefreshCw, Trash2, Upload as UploadIcon } from "lucide-react";
import { ChannelStatusBanner } from "../components/ChannelStatusBanner";
import {
  addChannel,
  deleteChannel,
  fetchCauseList,
  getChannels,
  getDistricts,
  getStoredCollection,
  getStoredDates,
  uploadCauseListFile,
} from "../services/api";
import type {
  ChannelAccessType,
  ChannelConfig,
  ChannelResult,
  FetchCauseListResponse,
} from "../types/causelist";

interface DashboardProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
  latestFetch: FetchCauseListResponse | null;
  onFetchComplete: (res: FetchCauseListResponse) => void;
}

export function Dashboard({
  selectedDate,
  onDateChange,
  latestFetch,
  onFetchComplete,
}: DashboardProps) {
  const [loading, setLoading] = useState(false);
  const [channels, setChannels] = useState<ChannelConfig[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [storedDates, setStoredDates] = useState<string[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [form] = Form.useForm();

  useEffect(() => {
    void loadMetadata();
  }, []);

  useEffect(() => {
    void loadStoredForDate(selectedDate);
  }, [selectedDate]);

  async function loadStoredForDate(dateStr: string) {
    try {
      const existing = await getStoredCollection(dateStr);
      if (existing) {
        onFetchComplete(existing);
      }
    } catch {
      // ignore if none stored yet
    }
  }

  async function loadMetadata() {
    try {
      const [ch, dist, dates] = await Promise.all([
        getChannels(),
        getDistricts(),
        getStoredDates(),
      ]);
      setChannels(ch);
      setDistricts(dist);
      setStoredDates(dates);
    } catch {
      message.error("Failed to load channels or districts from backend.");
    }
  }

  async function handleFetch() {
    setLoading(true);
    try {
      const res = await fetchCauseList(selectedDate);
      onFetchComplete(res);
      await loadMetadata();
      message.success(`Collected ${res.records_extracted} cause list records for ${selectedDate}`);
    } catch {
      message.error("Failed to fetch cause lists from backend.");
    } finally {
      setLoading(false);
    }
  }

  async function handleAddChannel(values: {
    name: string;
    username_or_link: string;
    district?: string;
    court_name?: string;
    access_type: ChannelAccessType;
  }) {
    try {
      await addChannel({
        name: values.name,
        username_or_link: values.username_or_link,
        district: values.district || "",
        court_name: values.court_name || "",
        access_type: values.access_type,
      });
      message.success("Channel added");
      setModalOpen(false);
      form.resetFields();
      await loadMetadata();
    } catch {
      message.error("Could not add channel");
    }
  }

  async function handleDeleteChannel(id: string) {
    try {
      await deleteChannel(id);
      message.success("Channel removed");
      await loadMetadata();
    } catch {
      message.error("Failed to remove channel");
    }
  }

  const statusTag = (status: ChannelResult["status"]) => {
    switch (status) {
      case "success":
        return <Tag color="green">SUCCESS</Tag>;
      case "empty":
        return <Tag color="default">EMPTY (NO LIST)</Tag>;
      case "failed":
        return <Tag color="red">FAILED</Tag>;
      default:
        return <Tag color="orange">UNCONFIGURED</Tag>;
    }
  };

  return (
    <div className="space-y-6">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-800 m-0">Daily Cause List Collection</h2>
            <p className="text-sm text-slate-500 m-0">
              Select a hearing date to collect, parse, and deduplicate cause lists from Telegram channels.
            </p>
          </div>
          <Space wrap>
            <DatePicker
              value={dayjs(selectedDate)}
              onChange={(d) => d && onDateChange(d.format("YYYY-MM-DD"))}
              allowClear={false}
            />
            <Button
              type="primary"
              icon={<RefreshCw size={16} />}
              loading={loading}
              onClick={handleFetch}
            >
              Fetch Cause Lists
            </Button>
            <Upload
              showUploadList={false}
              accept=".pdf,.xlsx,.xls,.csv,.png,.jpg,.jpeg"
              customRequest={async ({ file, onSuccess, onError }) => {
                try {
                  const res = await uploadCauseListFile(selectedDate, file as File);
                  onFetchComplete(res);
                  message.success("File parsed and merged into daily cause list");
                  onSuccess?.(res);
                } catch (err) {
                  message.error("Failed to parse uploaded file");
                  onError?.(err as Error);
                }
              }}
            >
              <Button icon={<UploadIcon size={16} />}>Upload PDF / Excel / Image</Button>
            </Upload>
          </Space>
        </div>
        {storedDates.length > 0 && (
          <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>Saved in Local DB:</span>
            {storedDates.map((d) => (
              <Tag
                key={d}
                color={d === selectedDate ? "blue" : "default"}
                className="cursor-pointer"
                onClick={() => onDateChange(d)}
              >
                {d}
              </Tag>
            ))}
          </div>
        )}
      </Card>

      <ChannelStatusBanner data={latestFetch} />

      {latestFetch && (
        <Row gutter={[16, 16]}>
          <Col xs={12} sm={6}>
            <Card>
              <Statistic title="Total Cases" value={latestFetch.records_extracted} />
            </Card>
          </Col>
          <Col xs={12} sm={6}>
            <Card>
              <Statistic title="Channels Checked" value={latestFetch.total_channels_checked} />
            </Card>
          </Col>
          <Col xs={12} sm={6}>
            <Card>
              <Statistic title="Documents Parsed" value={latestFetch.documents_downloaded} />
            </Card>
          </Col>
          <Col xs={12} sm={6}>
            <Card>
              <Statistic
                title="Needs Verification"
                value={latestFetch.records_requiring_verification}
                valueStyle={{
                  color: latestFetch.records_requiring_verification > 0 ? "#d97706" : "#16a34a",
                }}
              />
            </Card>
          </Col>
        </Row>
      )}

      {latestFetch && latestFetch.channel_results.length > 0 && (
        <Card title="Channel Collection Status">
          <Table
            rowKey="channel_id"
            dataSource={latestFetch.channel_results}
            pagination={false}
            size="small"
            columns={[
              { title: "Channel", dataIndex: "channel_name" },
              { title: "District", dataIndex: "district", render: (v) => v || "-" },
              { title: "Status", dataIndex: "status", render: statusTag },
              { title: "Messages", dataIndex: "messages_scanned" },
              { title: "Docs", dataIndex: "documents_downloaded" },
              { title: "Records", dataIndex: "records_extracted" },
              {
                title: "Error / Note",
                dataIndex: "error",
                render: (v) => (v ? <span className="text-red-600 text-xs">{v}</span> : "-"),
              },
            ]}
          />
        </Card>
      )}

      <Card
        title="Configured Telegram Channels"
        extra={
          <Button type="dashed" icon={<Plus size={16} />} onClick={() => setModalOpen(true)}>
            Add Channel
          </Button>
        }
      >
        <Table
          rowKey="id"
          dataSource={channels}
          pagination={false}
          size="small"
          locale={{ emptyText: "No channels configured in .env or UI yet (Demo mode will be used)." }}
          columns={[
            { title: "Name", dataIndex: "name" },
            { title: "Username / Invite Link", dataIndex: "username_or_link" },
            { title: "District", dataIndex: "district", render: (v) => v || "-" },
            { title: "Court", dataIndex: "court_name", render: (v) => v || "-" },
            {
              title: "Access",
              dataIndex: "access_type",
              render: (v) => <Tag color={v === "private" ? "purple" : "blue"}>{v}</Tag>,
            },
            {
              title: "Action",
              render: (_, rec) => (
                <Button
                  danger
                  type="text"
                  size="small"
                  icon={<Trash2 size={14} />}
                  onClick={() => handleDeleteChannel(rec.id)}
                />
              ),
            },
          ]}
        />
      </Card>

      <Modal
        open={modalOpen}
        title="Add Telegram Channel"
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
      >
        <Form form={form} layout="vertical" onFinish={handleAddChannel} initialValues={{ access_type: "public" }}>
          <Form.Item name="name" label="Display Name" rules={[{ required: true }]}>
            <Input placeholder="e.g. Bengaluru City Civil Cause List" />
          </Form.Item>
          <Form.Item name="username_or_link" label="Username or Invite Link" rules={[{ required: true }]}>
            <Input placeholder="e.g. @blr_causelist or https://t.me/+..." />
          </Form.Item>
          <Form.Item name="district" label="Default District">
            <Select
              allowClear
              showSearch
              placeholder="Select Karnataka district"
              options={districts.map((d) => ({ label: d, value: d }))}
            />
          </Form.Item>
          <Form.Item name="court_name" label="Default Court Name">
            <Input placeholder="Optional default court name" />
          </Form.Item>
          <Form.Item name="access_type" label="Channel Type">
            <Select
              options={[
                { label: "Public Channel", value: "public" },
                { label: "Private Channel (Member)", value: "private" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

