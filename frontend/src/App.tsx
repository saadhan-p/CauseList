import { useState } from "react";
import { ConfigProvider, Layout, Menu } from "antd";
import dayjs from "dayjs";
import { BarChart3, LayoutDashboard, ListFilter, Scale } from "lucide-react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { CauseList } from "./pages/CauseList";
import { Dashboard } from "./pages/Dashboard";
import { Reports } from "./pages/Reports";
import type { FetchCauseListResponse } from "./types/causelist";

const { Header, Sider, Content } = Layout;

function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const [selectedDate, setSelectedDate] = useState(dayjs().format("YYYY-MM-DD"));
  const [latestFetch, setLatestFetch] = useState<FetchCauseListResponse | null>(null);

  const menuItems = [
    { key: "/", icon: <LayoutDashboard size={16} />, label: "Dashboard" },
    { key: "/causelist", icon: <ListFilter size={16} />, label: "Cause List" },
    { key: "/reports", icon: <BarChart3 size={16} />, label: "Reports" },
  ];

  return (
    <Layout className="min-h-screen">
      <Sider breakpoint="lg" collapsedWidth="0" theme="dark" width={230}>
        <div className="flex items-center gap-2 px-4 py-4 text-white font-semibold text-base border-b border-slate-700">
          <Scale size={20} className="text-amber-400 shrink-0" />
          <span className="truncate">KA Cause List</span>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Header className="bg-white border-b border-slate-200 px-6 flex items-center justify-between">
          <h1 className="text-base font-semibold text-slate-800 m-0">
            Karnataka Judiciary Cause List Aggregator
          </h1>
          <span className="text-xs text-slate-500">Hearing Date: {selectedDate}</span>
        </Header>
        <Content className="p-6 max-w-7xl w-full mx-auto">
          <Routes>
            <Route
              path="/"
              element={
                <Dashboard
                  selectedDate={selectedDate}
                  onDateChange={setSelectedDate}
                  latestFetch={latestFetch}
                  onFetchComplete={setLatestFetch}
                />
              }
            />
            <Route
              path="/causelist"
              element={
                <CauseList
                  selectedDate={selectedDate}
                  onDateChange={setSelectedDate}
                  latestFetch={latestFetch}
                />
              }
            />
            <Route
              path="/reports"
              element={<Reports selectedDate={selectedDate} onDateChange={setSelectedDate} />}
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Content>
      </Layout>
    </Layout>
  );
}

export default function App() {
  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: "#1e3a5f",
          borderRadius: 6,
        },
      }}
    >
      <BrowserRouter>
        <AppShell />
      </BrowserRouter>
    </ConfigProvider>
  );
}
