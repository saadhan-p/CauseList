import type { ChannelResult, DailySummaryResponse, FetchCauseListResponse } from "../types/causelist";

export interface CollectionDiagnostic {
  id: string;
  severity: "error" | "warning";
  title: string;
  rawMessage: string;
  url?: string;
  cause: string;
  fixSteps: string[];
  recommendedAction: "retry" | "upload" | "channels" | "auth";
}

function extractUrl(text: string): { cleanText: string; url?: string } {
  const match = text.match(/\[url:\s*(https?:\/\/[^\]]+)\]/i);
  if (!match) {
    return { cleanText: text };
  }
  return {
    cleanText: text.replace(match[0], "").trim(),
    url: match[1].trim(),
  };
}

export function diagnoseMessage(raw: string, idPrefix: string): CollectionDiagnostic {
  const { cleanText, url } = extractUrl(raw);
  const lower = cleanText.toLowerCase();

  if (lower.includes("not authorized") || lower.includes("otp")) {
    return {
      id: idPrefix,
      severity: "error",
      title: "Telegram Session Not Authorized",
      rawMessage: cleanText,
      cause: "Your Telegram MTProto session is missing or expired.",
      fixSteps: [
        "Open a terminal inside backend/ and run: ./venv/bin/python -m scripts.telegram_login",
        "Complete the OTP verification sent to your Telegram app, then click Retry Fetch.",
      ],
      recommendedAction: "auth",
    };
  }

  if (lower.includes("api credentials missing")) {
    return {
      id: idPrefix,
      severity: "error",
      title: "Telegram API Credentials Missing",
      rawMessage: cleanText,
      cause: "TELEGRAM_API_ID or TELEGRAM_API_HASH is empty in backend/.env.",
      fixSteps: [
        "Add TELEGRAM_API_ID and TELEGRAM_API_HASH from https://my.telegram.org into backend/.env.",
        "Restart the backend server and click Retry Fetch.",
      ],
      recommendedAction: "auth",
    };
  }

  if (lower.includes("floodwait") || lower.includes("wait of")) {
    return {
      id: idPrefix,
      severity: "warning",
      title: "Telegram Rate Limit (FloodWait)",
      rawMessage: cleanText,
      cause: "Telegram temporarily throttled repeated requests from this account.",
      fixSteps: [
        "Wait for the cooldown duration shown in the error message.",
        "Avoid clicking Fetch repeatedly in short succession, then click Retry Fetch.",
      ],
      recommendedAction: "retry",
    };
  }

  if (
    lower.includes("cannot find any entity") ||
    lower.includes("username not occupied") ||
    lower.includes("private") ||
    lower.includes("no enabled telegram channels")
  ) {
    return {
      id: idPrefix,
      severity: "error",
      title: "Channel Unreachable or Not Joined",
      rawMessage: cleanText,
      cause: "The Telegram channel handle/invite link is invalid, or your account hasn't joined a private group.",
      fixSteps: [
        "Open the link in Telegram and verify your account is a member of the channel.",
        "Check the handle/URL in Channel Feeds (use @username or https://t.me/...).",
      ],
      recommendedAction: "channels",
    };
  }

  if (
    lower.includes("timeout") ||
    lower.includes("could not load") ||
    lower.includes("fetch failed") ||
    lower.includes("http") ||
    lower.includes("connect")
  ) {
    const hallMatch = cleanText.match(/'([^']+)'/);
    const hallLabel = hallMatch ? `Court Hall ${hallMatch[1]}` : "Linked Cause List";
    return {
      id: idPrefix,
      severity: "warning",
      title: `${hallLabel} Could Not Load`,
      rawMessage: cleanText,
      url,
      cause: "The court website was slow, offline, or timed out while downloading this specific list.",
      fixSteps: [
        "Click Retry Fetch — transient court-server timeouts often succeed on a second attempt.",
        url
          ? "Or open the failed link directly in your browser, save the page/PDF, and upload it via Manual Upload."
          : "If the court server stays down, download the PDF/Excel from Telegram and upload it via Manual Upload.",
      ],
      recommendedAction: "retry",
    };
  }

  if (lower.includes("returned 0 parsed cases") || lower.includes("unrecognized layout")) {
    const hallMatch = cleanText.match(/'([^']+)'/);
    const hallLabel = hallMatch ? `Court Hall ${hallMatch[1]}` : "Document";
    return {
      id: idPrefix,
      severity: "warning",
      title: `${hallLabel} Loaded 0 Cases`,
      rawMessage: cleanText,
      url,
      cause: "The page returned no standard table rows (it may be an empty sitting, a notice image, or a different format).",
      fixSteps: [
        url
          ? "Open the link to confirm whether the court hall has cases listed for this date."
          : "Inspect the source message on Telegram for an alternate PDF/Excel attachment.",
        "If cases exist in a scanned PDF/image, upload it via Manual Upload.",
      ],
      recommendedAction: "upload",
    };
  }

  if (lower.includes("ocr") || lower.includes("unsupported attachment") || lower.includes("tesseract")) {
    return {
      id: idPrefix,
      severity: "warning",
      title: "Attachment Parsing / OCR Issue",
      rawMessage: cleanText,
      cause: "A posted image or scanned document could not be OCR-parsed automatically.",
      fixSteps: [
        "Install rapidocr-onnxruntime in backend/venv or install Tesseract OCR on your machine.",
        "Alternatively, upload a text-based PDF or Excel version in Manual Upload.",
      ],
      recommendedAction: "upload",
    };
  }

  return {
    id: idPrefix,
    severity: "warning",
    title: "Collection Warning",
    rawMessage: cleanText,
    url,
    cause: "Part of the collection returned an unexpected warning.",
    fixSteps: [
      "Click Retry Fetch to re-check the channel.",
      "If the issue persists for a specific file, upload it manually in Manual Upload.",
    ],
    recommendedAction: "retry",
  };
}

export function buildCollectionDiagnostics(
  data: FetchCauseListResponse | DailySummaryResponse
): CollectionDiagnostic[] {
  const diagnostics: CollectionDiagnostic[] = [];
  const seen = new Set<string>();

  const failedChannels: ChannelResult[] = (data.channel_results || []).filter(
    (c) => c.status === "failed" || c.status === "unconfigured"
  );

  for (const ch of failedChannels) {
    const msg = `Channel '${ch.channel_name}' failed: ${ch.error || "Unknown error"}`;
    seen.add(msg);
    const diag = diagnoseMessage(msg, `ch_${ch.channel_id}`);
    diag.severity = "error";
    diagnostics.push(diag);
  }

  for (let i = 0; i < (data.warnings || []).length; i++) {
    const w = data.warnings[i];
    if (seen.has(w)) continue;
    seen.add(w);
    diagnostics.push(diagnoseMessage(w, `warn_${i}`));
  }

  const totalExtracted =
    "records_extracted" in data ? data.records_extracted : data.total_records;

  if (
    diagnostics.length === 0 &&
    !data.is_demo_data &&
    data.total_channels_checked > 0 &&
    totalExtracted === 0
  ) {
    diagnostics.push({
      id: "empty_all",
      severity: "warning",
      title: `No Cause Lists Found for ${data.hearing_date}`,
      rawMessage: `Scanned ${data.total_channels_checked} channel(s), but 0 cases matched ${data.hearing_date}.`,
      cause: "Channels have not posted lists for this date yet, or posts use a different date format.",
      fixSteps: [
        "Verify the selected Hearing Date matches the cause list date posted on Telegram.",
        "If the channel posted a PDF/Excel without a date in the filename, upload it directly in Manual Upload.",
      ],
      recommendedAction: "upload",
    });
  }

  return diagnostics;
}
