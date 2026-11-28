import { useEffect, useState } from "react";
import {
  Button,
  Card,
  Col,
  DatePicker,
  Input,
  Row,
  Select,
  Space,
  Table,
  Tag,
  message,
} from "antd";
import dayjs from "dayjs";
import { Download, FileSpreadsheet, Search } from "lucide-react";
import { CaseDetailModal } from "../components/CaseDetailModal";
import { ChannelStatusBanner } from "../components/ChannelStatusBanner";
import { exportFile, getDistricts, searchCauseList } from "../services/api";
import type { CauseListRecord, FetchCauseListResponse } from "../types/causelist";

interface CauseListProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
  latestFetch: FetchCauseListResponse | null;
}

export function CauseList({ selectedDate, onDateChange, latestFetch }: CauseListProps) {
  const [records, setRecords] = useState<CauseListRecord[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState<"pdf" | "excel" | null>(null);
  const [selectedCase, setSelectedCase] = useState<CauseListRecord | null>(null);

  const [lawyerName, setLawyerName] = useState("");
  const [courtHall, setCourtHall] = useState("");
  const [district, setDistrict] = useState<string | undefined>(undefined);
  const [courtName, setCourtName] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    void getDistricts().then(setDistricts).catch(() => { });
  }, []);

  useEffect(() => {
    void runSearch();
  }, [selectedDate, latestFetch]);

  async function runSearch() {
    setLoading(true);
    try {
      const data = await searchCauseList({
        hearing_date: selectedDate,
        lawyer_name: lawyerName || undefined,
        court_hall: courtHall || undefined,
        district: district || undefined,
        court_name: courtName || undefined,
        query: query || undefined,
      });
      setRecords(data);
    } catch {
      message.error("Failed to search cause list");
    } finally {
      setLoading(false);
    }
  }

  async function handleExport(format: "pdf" | "excel") {
    setExporting(format);
    try {
      await exportFile(format, {
        hearing_date: selectedDate,
        lawyer_name: lawyerName || undefined,
        court_hall: courtHall || undefined,
        district: district || undefined,
        court_name: courtName || undefined,
        query: query || undefined,
      });
    } catch {
      message.error(`Failed to export ${format.toUpperCase()}`);
    } finally {
      setExporting(null);
    }
  }

  return (
    <div className="space-y-4">
      <ChannelStatusBanner data={latestFetch} />

      <Card>
        <Row gutter={[12, 12]} align="bottom">
          <Col xs={24} sm={12} md={4}>
            <div className="text-xs font-medium text-slate-500 mb-1">Hearing Date</div>
            <DatePicker
              className="w-full"
              value={dayjs(selectedDate)}
              onChange={(d) => d && onDateChange(d.format("YYYY-MM-DD"))}
              allowClear={false}
            />
          </Col>
          <Col xs={24} sm={12} md={5}>
            <div className="text-xs font-medium text-slate-500 mb-1">Lawyer / Advocate</div>
            <Input
              placeholder="e.g. Manjunath"
              value={lawyerName}
              onChange={(e) => setLawyerName(e.target.value)}
              onPressEnter={runSearch}
              allowClear
            />
          </Col>
          <Col xs={24} sm={12} md={4}>
            <div className="text-xs font-medium text-slate-500 mb-1">Court Hall</div>
            <Input
              placeholder="e.g. SCCH12 or SCCH-12"
              value={courtHall}
              onChange={(e) => setCourtHall(e.target.value)}
              onPressEnter={runSearch}
              allowClear
            />
          </Col>
          <Col xs={24} sm={12} md={4}>
            <div className="text-xs font-medium text-slate-500 mb-1">District</div>
            <Select
              className="w-full"
              placeholder="All Districts"
              value={district}
              onChange={(v) => setDistrict(v)}
              allowClear
              showSearch
              options={districts.map((d) => ({ label: d, value: d }))}
            />
          </Col>
          <Col xs={24} sm={12} md={4}>
            <div className="text-xs font-medium text-slate-500 mb-1">Court Name</div>
            <Input
              placeholder="e.g. Small Causes"
              value={courtName}
              onChange={(e) => setCourtName(e.target.value)}
              onPressEnter={runSearch}
              allowClear
            />
          </Col>
          <Col xs={24} sm={12} md={3}>
            <Button type="primary" className="w-full" icon={<Search size={16} />} onClick={runSearch}>
              Filter
            </Button>
          </Col>
        </Row>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <Input
            className="max-w-md"
            placeholder="Search by case number, petitioner, respondent, or judge..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onPressEnter={runSearch}
            allowClear
          />
          <Space>
            <Button
              icon={<Download size={16} />}
              loading={exporting === "pdf"}
              onClick={() => handleExport("pdf")}
              disabled={records.length === 0}
            >
              Export PDF
            </Button>
            <Button
              icon={<FileSpreadsheet size={16} />}
              loading={exporting === "excel"}
              onClick={() => handleExport("excel")}
              disabled={records.length === 0}
            >
              Export Excel
            </Button>
          </Space>
        </div>
      </Card>

      <Card title={`Cause List Cases (${records.length})`}>
        <Table
          rowKey={(r) => `${r.case_number}_${r.court_hall}_${r.source_message_id}`}
          loading={loading}
          dataSource={records}
          pagination={{ pageSize: 15 }}
          scroll={{ x: 900 }}
          onRow={(record) => ({
            onClick: () => setSelectedCase(record),
            className: "cursor-pointer",
          })}
          columns={[
            {
              title: "Case No.",
              dataIndex: "case_number",
              sorter: (a, b) => (a.case_number || "").localeCompare(b.case_number || ""),
              render: (v, rec) => (
                <Space>
                  <span className="font-medium text-blue-700">{v || "Unnumbered"}</span>
                  {rec.needs_verification && <Tag color="orange">Verify</Tag>}
                </Space>
              ),
            },
            {
              title: "Court Hall",
              dataIndex: "court_hall",
              sorter: (a, b) => (a.court_hall || "").localeCompare(b.court_hall || ""),
              render: (v) => (v ? <Tag color="geekblue">{v}</Tag> : "-"),
            },
            {
              title: "District",
              dataIndex: "district",
              sorter: (a, b) => (a.district || "").localeCompare(b.district || ""),
              render: (v) => v || "-",
            },
            {
              title: "Court",
              dataIndex: "court_name",
              sorter: (a, b) => (a.court_name || "").localeCompare(b.court_name || ""),
              render: (v) => v || "-",
            },
            {
              title: "Parties",
              render: (_, rec) =>
                rec.petitioner || rec.respondent
                  ? `${rec.petitioner || "?"} vs ${rec.respondent || "?"}`
                  : "-",
            },
            {
              title: "Advocate",
              dataIndex: "lawyer_name",
              sorter: (a, b) => (a.lawyer_name || "").localeCompare(b.lawyer_name || ""),
              render: (v) => v || "-",
            },
            {
              title: "Stage",
              dataIndex: "case_stage",
              sorter: (a, b) => (a.case_stage || "").localeCompare(b.case_stage || ""),
              render: (v) => (v ? <Tag color="blue">{v}</Tag> : "-"),
            },
            {
              title: "Source",
              render: (_, rec) => (
                <span className="text-xs text-slate-500">
                  {rec.telegram_channel}
                  {rec.source_references.length > 1 && (
                    <Tag className="ml-1" color="purple">
                      +{rec.source_references.length - 1} repost
                    </Tag>
                  )}
                </span>
              ),
            },
          ]}
        />
      </Card>

      <CaseDetailModal record={selectedCase} onClose={() => setSelectedCase(null)} />
    </div>
  );
}


