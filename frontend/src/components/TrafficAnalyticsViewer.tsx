import { useEffect, useState } from "react";
import { Button, Select, Spin, message } from "antd";
import {
  Activity,
  CheckCircle2,
  Eye,
  Globe,
  Monitor,
  RefreshCw,
  Search,
  Smartphone,
  Tablet,
  Users,
} from "lucide-react";
import { getMakeListFetches, getTrafficAnalytics, type MakeListFetchItem } from "../services/api";
import type { TrafficAnalyticsResponse } from "../types/causelist";

export function TrafficAnalyticsViewer() {
  const [days, setDays] = useState<number>(14);
  const [data, setData] = useState<TrafficAnalyticsResponse | null>(null);
  const [makeListFetches, setMakeListFetches] = useState<MakeListFetchItem[]>([]);
  const [loading, setLoading] = useState(false);

  async function loadTraffic(windowDays = days) {
    setLoading(true);
    try {
      const [res, fetchesRes] = await Promise.all([
        getTrafficAnalytics(windowDays),
        getMakeListFetches(7).catch(() => ({ days: 7, total: 0, items: [] })),
      ]);
      setData(res);
      setMakeListFetches(fetchesRes.items);
    } catch {
      message.error("Could not load traffic analytics.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTraffic(days);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days]);

  const maxDailyViews = Math.max(
    1,
    ...(data?.daily_series || []).map((point) => point.views)
  );

  const deviceIcon = (device: string) => {
    if (device === "mobile") return <Smartphone size={14} className="text-emerald-600" />;
    if (device === "tablet") return <Tablet size={14} className="text-amber-600" />;
    return <Monitor size={14} className="text-slate-700" />;
  };

  return (
    <div className="space-y-5">
      {/* Header Bar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-bold text-slate-900 m-0 flex items-center gap-2">
            <Activity size={16} className="text-slate-700" />
            Public Visitor Traffic &amp; SEO Overview
          </h2>
          <p className="text-xs text-slate-500 m-0 mt-1">
            First-party anonymized visitor metrics stored in PostgreSQL (no cookies or raw IPs stored).
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Select
            size="small"
            value={days}
            onChange={setDays}
            style={{ width: 135 }}
            options={[
              { label: "Last 7 days", value: 7 },
              { label: "Last 14 days", value: 14 },
              { label: "Last 30 days", value: 30 },
              { label: "Last 90 days", value: 90 },
            ]}
          />
          <Button
            size="small"
            icon={<RefreshCw size={13} className={loading ? "animate-spin" : ""} />}
            onClick={() => void loadTraffic(days)}
          >
            Refresh
          </Button>
        </div>
      </div>

      {loading && !data ? (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-10 text-center">
          <Spin />
        </div>
      ) : (
        <>
          {/* KPI Summary Row */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
            <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
              <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
                <span>Views Today (IST)</span>
                <Eye size={14} className="text-slate-400" />
              </div>
              <div className="text-2xl font-bold text-slate-900 mt-1.5 tabular-nums">
                {data?.today_views ?? 0}
              </div>
              <div className="text-[11px] text-emerald-700 font-medium mt-1">
                {data?.today_unique_visitors ?? 0} unique visitor(s)
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
              <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
                <span>Last 7 Days</span>
                <Users size={14} className="text-slate-400" />
              </div>
              <div className="text-2xl font-bold text-slate-900 mt-1.5 tabular-nums">
                {data?.week_views ?? 0}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {data?.week_unique_visitors ?? 0} unique visitor-days
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
              <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
                <span>Last {days} Days</span>
                <Activity size={14} className="text-slate-400" />
              </div>
              <div className="text-2xl font-bold text-slate-900 mt-1.5 tabular-nums">
                {data?.period_views ?? 0}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {data?.period_unique_visitors ?? 0} unique visitor-days
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
              <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
                <span>All-Time Views</span>
                <Globe size={14} className="text-slate-400" />
              </div>
              <div className="text-2xl font-bold text-slate-900 mt-1.5 tabular-nums">
                {data?.all_time_views ?? 0}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {data?.all_time_unique_visitors ?? 0} cumulative unique
              </div>
            </div>
          </div>

          {/* Daily Traffic Bar Chart */}
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 m-0">
                Daily Views Trend (Last {days} Days)
              </h3>
              <span className="text-[11px] text-slate-400">Hover bars for daily counts</span>
            </div>

            <div className="flex items-end gap-1.5 h-36 pt-4 overflow-x-auto pb-1">
              {(data?.daily_series || []).map((pt) => {
                const heightPct = pt.views > 0 ? Math.max(8, Math.round((pt.views / maxDailyViews) * 100)) : 3;
                return (
                  <div
                    key={pt.date}
                    title={`${pt.date}: ${pt.views} views (${pt.unique_visitors} unique)`}
                    className="flex-1 min-w-[20px] flex flex-col items-center gap-1 group"
                  >
                    <span className="text-[10px] font-mono text-slate-500 opacity-0 group-hover:opacity-100 transition-opacity">
                      {pt.views}
                    </span>
                    <div className="w-full h-24 flex items-end justify-center">
                      <div
                        style={{ height: `${heightPct}%` }}
                        className={`w-full max-w-[26px] rounded-t-md transition-all ${
                          pt.views > 0
                            ? "bg-slate-900 group-hover:bg-rose-900"
                            : "bg-slate-100"
                        }`}
                      />
                    </div>
                    <span className="text-[10px] text-slate-400 font-mono truncate max-w-full">
                      {pt.date.slice(5)}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Pages, Devices & Referrers */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs space-y-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 m-0">
                Top Public Pages
              </h3>
              {!data?.top_pages.length ? (
                <div className="text-xs text-slate-400 italic py-3">No page views recorded yet.</div>
              ) : (
                <div className="space-y-2">
                  {data.top_pages.map((p) => (
                    <div
                      key={p.path}
                      className="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 last:border-b-0"
                    >
                      <div className="min-w-0 pr-2">
                        <div className="font-semibold text-slate-800 truncate">{p.label}</div>
                        <div className="text-[10px] text-slate-400 font-mono truncate">{p.path}</div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="font-bold text-slate-900 tabular-nums">{p.views}</div>
                        <div className="text-[10px] text-slate-400">{p.unique_visitors} uniq</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs space-y-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 m-0">
                Visitor Devices
              </h3>
              {!data?.device_breakdown.length ? (
                <div className="text-xs text-slate-400 italic py-3">No device data yet.</div>
              ) : (
                <div className="space-y-2.5">
                  {data.device_breakdown.map((d) => (
                    <div key={d.device} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="flex items-center gap-1.5 font-medium text-slate-800 capitalize">
                          {deviceIcon(d.device)}
                          {d.device}
                        </span>
                        <span className="font-semibold text-slate-700 tabular-nums">
                          {d.views} ({d.share_percent}%)
                        </span>
                      </div>
                      <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-slate-900 rounded-full"
                          style={{ width: `${Math.min(100, d.share_percent)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs space-y-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 m-0">
                Traffic Sources
              </h3>
              {!data?.top_referrers.length ? (
                <div className="text-xs text-slate-400 italic py-3">No referrer data yet.</div>
              ) : (
                <div className="space-y-2">
                  {data.top_referrers.map((r) => (
                    <div
                      key={r.referrer}
                      className="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 last:border-b-0"
                    >
                      <span className="font-medium text-slate-700 truncate pr-2">
                        {r.referrer === "direct" ? "Direct / Bookmark / App" : r.referrer}
                      </span>
                      <span className="font-bold text-slate-900 tabular-nums shrink-0">{r.views}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Beginner-friendly SEO & Google Search Readiness */}
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs space-y-3">
            <div className="flex items-center gap-2">
              <Search size={15} className="text-slate-700" />
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 m-0">
                SEO &amp; Google Search Readiness
              </h3>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 text-xs">
              {[
                { label: "robots.txt blocks /admin & /api/", path: "/robots.txt" },
                { label: "sitemap.xml lists public pages", path: "/sitemap.xml" },
                { label: "WhatsApp / Social card (og-image.png)", path: "/og-image.png" },
                { label: "Per-page titles & meta descriptions", path: "Built-in" },
                { label: "Schema.org WebApplication JSON-LD", path: "Built-in" },
                { label: "Optional GA4 hook (VITE_GA_MEASUREMENT_ID)", path: "Ready" },
              ].map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200/70"
                >
                  <span className="flex items-center gap-1.5 text-slate-800 font-medium">
                    <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
                    {item.label}
                  </span>
                  <span className="text-[10px] font-mono text-slate-500 shrink-0">{item.path}</span>
                </div>
              ))}
            </div>

            <div className="text-xs text-slate-600 bg-amber-50/70 border border-amber-200/70 rounded-xl p-3 space-y-1">
              <div className="font-semibold text-amber-950">
                When you connect your custom domain (e.g. easycourts.in):
              </div>
              <div>
                1. Replace <code className="font-mono bg-amber-100/70 px-1 rounded">easycourts.yourdomain.com</code> in{" "}
                <code className="font-mono bg-amber-100/70 px-1 rounded">frontend/public/robots.txt</code> and{" "}
                <code className="font-mono bg-amber-100/70 px-1 rounded">sitemap.xml</code> with your real domain.
              </div>
              <div>
                2. Submit <code className="font-mono bg-amber-100/70 px-1 rounded">https://your-domain/sitemap.xml</code> in{" "}
                <strong>Google Search Console</strong> to see which court keywords bring people from Google Search.
              </div>
            </div>
          </div>

          {/* Recent Make List Fetches (Last 7 Days) */}
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900 m-0">
                  Recent Make List Fetches (Last 7 Days)
                </h3>
                <p className="text-xs text-slate-500 m-0">
                  Advocate names searched via Make List Generate, with timestamp and device.
                </p>
              </div>
              <span className="text-xs font-semibold text-slate-500 font-mono">
                {makeListFetches.length} {makeListFetches.length === 1 ? "fetch" : "fetches"}
              </span>
            </div>

            {makeListFetches.length === 0 ? (
              <div className="text-xs text-slate-400 py-6 text-center bg-slate-50/60 rounded-xl border border-dashed border-slate-200">
                No Make List fetches recorded in the last 7 days.
              </div>
            ) : (
              <div className="overflow-x-auto max-h-80 overflow-y-auto border border-slate-100 rounded-xl">
                <table className="w-full text-left border-collapse text-xs">
                  <thead className="bg-slate-50 text-slate-500 uppercase text-[10px] tracking-wider sticky top-0">
                    <tr>
                      <th className="py-2.5 px-3 font-semibold">Lawyer Name(s)</th>
                      <th className="py-2.5 px-3 font-semibold">Time / Date</th>
                      <th className="py-2.5 px-3 font-semibold">Device</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {makeListFetches.map((item) => (
                      <tr key={item.id} className="hover:bg-slate-50/70">
                        <td className="py-2.5 px-3 font-semibold text-slate-900">
                          {item.lawyer_names}
                        </td>
                        <td className="py-2.5 px-3 text-slate-600 font-mono whitespace-nowrap">
                          {item.created_at}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700 whitespace-nowrap">
                          <span className="inline-flex items-center gap-1.5 capitalize">
                            {deviceIcon(item.device_type)}
                            {item.device_type}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
