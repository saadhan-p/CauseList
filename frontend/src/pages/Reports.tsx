import { useEffect, useState } from "react";
import { Card, DatePicker, Table, Tabs, Tag, message } from "antd";
import dayjs from "dayjs";
import { getCourtHallReport, getLawyerReport } from "../services/api";
import type { CourtHallReportItem, LawyerReportItem } from "../types/causelist";

interface ReportsProps {
  selectedDate: string;
  onDateChange: (date: string) => void;
}

export function Reports({ selectedDate, onDateChange }: ReportsProps) {
  const [lawyerData, setLawyerData] = useState<LawyerReportItem[]>([]);
  const [hallData, setHallData] = useState<CourtHallReportItem[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    void loadReports();
  }, [selectedDate]);

  async function loadReports() {
    setLoading(true);
    try {
      const [lawyers, halls] = await Promise.all([
        getLawyerReport(selectedDate),
        getCourtHallReport(selectedDate),
      ]);
      setLawyerData(lawyers);
      setHallData(halls);
    } catch {
      message.error("Failed to load reports");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-800 m-0">
              Lawyer-wise & Court-Hall-wise Reports
            </h2>
            <p className="text-sm text-slate-500 m-0">
              Grouped breakdown of extracted daily cases for {selectedDate}.
            </p>
          </div>
          <DatePicker
            value={dayjs(selectedDate)}
            onChange={(d) => d && onDateChange(d.format("YYYY-MM-DD"))}
            allowClear={false}
          />
        </div>
      </Card>

      <Card>
        <Tabs
          items={[
            {
              key: "lawyers",
              label: `Lawyer-wise (${lawyerData.length})`,
              children: (
                <Table
                  rowKey="lawyer_name"
                  loading={loading}
                  dataSource={lawyerData}
                  expandable={{
                    expandedRowRender: (item) => (
                      <Table
                        size="small"
                        pagination={false}
                        rowKey={(c) => `${c.case_number}_${c.source_message_id}`}
                        dataSource={item.cases}
                        columns={[
                          { title: "Case No.", dataIndex: "case_number" },
                          { title: "Court Hall", dataIndex: "court_hall" },
                          { title: "District", dataIndex: "district" },
                          { title: "Stage", dataIndex: "case_stage" },
                        ]}
                      />
                    ),
                  }}
                  columns={[
                    { title: "Advocate Name", dataIndex: "lawyer_name" },
                    { title: "Total Cases", dataIndex: "total_cases" },
                    {
                      title: "Districts",
                      dataIndex: "districts",
                      render: (items: string[]) => items.map((d) => <Tag key={d}>{d}</Tag>),
                    },
                    {
                      title: "Court Halls",
                      dataIndex: "court_halls",
                      render: (items: string[]) =>
                        items.map((h) => (
                          <Tag color="geekblue" key={h}>
                            {h}
                          </Tag>
                        )),
                    },
                  ]}
                />
              ),
            },
            {
              key: "halls",
              label: `Court-Hall-wise (${hallData.length})`,
              children: (
                <Table
                  rowKey={(r) => `${r.district}_${r.court_hall}_${r.court_name}`}
                  loading={loading}
                  dataSource={hallData}
                  expandable={{
                    expandedRowRender: (item) => (
                      <Table
                        size="small"
                        pagination={false}
                        rowKey={(c) => `${c.case_number}_${c.source_message_id}`}
                        dataSource={item.cases}
                        columns={[
                          { title: "Case No.", dataIndex: "case_number" },
                          { title: "Advocate", dataIndex: "lawyer_name" },
                          {
                            title: "Parties",
                            render: (_, c) => `${c.petitioner} vs ${c.respondent}`,
                          },
                          { title: "Stage", dataIndex: "case_stage" },
                        ]}
                      />
                    ),
                  }}
                  columns={[
                    {
                      title: "Court Hall",
                      dataIndex: "court_hall",
                      render: (v) => <Tag color="geekblue">{v}</Tag>,
                    },
                    { title: "Court Name", dataIndex: "court_name" },
                    { title: "District", dataIndex: "district" },
                    { title: "Judge", dataIndex: "judge_name", render: (v) => v || "-" },
                    { title: "Total Cases", dataIndex: "total_cases" },
                  ]}
                />
              ),
            },
          ]}
        />
      </Card>
    </div>
  );
}

