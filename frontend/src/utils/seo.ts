import { trackPageVisit } from "../services/api";

interface RouteSeoMeta {
  title: string;
  description: string;
  robots: string;
}

const ROUTE_SEO: Record<string, RouteSeoMeta> = {
  "/": {
    title: "EasyCourts — Bengaluru & Karnataka Court Cause Lists",
    description:
      "Search daily Bengaluru & Karnataka court cause lists across CMM, City Civil, Nyaya Degula, Small Causes, Mayo Hall & Commercial Court, and generate Lawyer Lists & Process Memo PDFs.",
    robots: "index, follow",
  },
  "/excel-filler": {
    title: "Bulk Excel Case Filler — EasyCourts",
    description:
      "Upload a case Excel workbook to scrape live Bengaluru eCourts status, hearing dates, parties, and download a 22-column court report.",
    robots: "index, follow",
  },
  "/reports": {
    title: "Court Analytics & Frequent Lawyers — EasyCourts",
    description:
      "View daily court hall workload, case stage distributions, and frequent advocate appearance summaries across Karnataka courts.",
    robots: "index, follow",
  },
};

function setMetaTag(attr: "name" | "property", key: string, content: string): void {
  let el = document.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.setAttribute("content", content);
}

let lastTrackedPath = "";
let lastTrackedAt = 0;

function sendOptionalGa4PageView(path: string, title: string): void {
  const gaId = (import.meta.env.VITE_GA_MEASUREMENT_ID || "").trim();
  if (!gaId) return;
  const w = window as unknown as {
    dataLayer?: unknown[];
    gtag?: (...args: unknown[]) => void;
    __ecGaInitialized?: string;
  };
  if (!w.__ecGaInitialized) {
    w.__ecGaInitialized = gaId;
    w.dataLayer = w.dataLayer || [];
    w.gtag = function gtag(...args: unknown[]) {
      w.dataLayer?.push(args);
    };
    w.gtag("js", new Date());
    w.gtag("config", gaId, { send_page_view: false });

    const script = document.createElement("script");
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(gaId)}`;
    document.head.appendChild(script);
  }
  w.gtag?.("event", "page_view", {
    page_path: path,
    page_title: title,
  });
}

export function applyRouteSeoAndTrack(pathname: string): void {
  const cleanPath = pathname !== "/" ? pathname.replace(/\/+$/, "") : "/";
  const meta = ROUTE_SEO[cleanPath] || ROUTE_SEO["/"];

  document.title = meta.title;
  setMetaTag("name", "description", meta.description);
  setMetaTag("name", "robots", meta.robots);
  setMetaTag("property", "og:title", meta.title);
  setMetaTag("property", "og:description", meta.description);

  // Deduplicate StrictMode double-invocations on mount
  const now = Date.now();
  if (lastTrackedPath === cleanPath && now - lastTrackedAt < 1500) {
    return;
  }
  lastTrackedPath = cleanPath;
  lastTrackedAt = now;

  sendOptionalGa4PageView(cleanPath, meta.title);
  void trackPageVisit(cleanPath, document.referrer).catch(() => {
    // Analytics must never interrupt user browsing
  });
}

export function applyAdminSeo(): void {
  document.title = "Admin Console — EasyCourts";
  setMetaTag(
    "name",
    "description",
    "EasyCourts Admin Operations Console for cause list ingestion, eCourts sync, and diagnostics."
  );
  setMetaTag("name", "robots", "noindex, nofollow");
}
