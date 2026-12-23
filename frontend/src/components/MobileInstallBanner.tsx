import { useEffect, useState } from "react";
import { Download, Share, X } from "lucide-react";
import { EasyCourtsLogo } from "./EasyCourtsLogo";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const DISMISS_KEY = "easycourts_install_dismissed";

export function MobileInstallBanner() {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [dismissed, setDismissed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(DISMISS_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [showIosTip, setShowIosTip] = useState(false);

  const isStandalone =
    typeof window !== "undefined" &&
    (window.matchMedia("(display-mode: standalone)").matches ||
      (window.navigator as Navigator & { standalone?: boolean }).standalone === true);

  const isIos =
    typeof navigator !== "undefined" && /iphone|ipad|ipod/i.test(navigator.userAgent);

  useEffect(() => {
    const handler = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };
    window.addEventListener("beforeinstallprompt", handler);
    return () => window.removeEventListener("beforeinstallprompt", handler);
  }, []);

  if (dismissed || isStandalone) {
    return null;
  }

  async function handleInstall() {
    if (deferredPrompt) {
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice;
      if (choice.outcome === "accepted") {
        setDismissed(true);
      }
      setDeferredPrompt(null);
      return;
    }
    if (isIos) {
      setShowIosTip((prev) => !prev);
      return;
    }
    setShowIosTip((prev) => !prev);
  }

  function handleDismiss() {
    setDismissed(true);
    try {
      localStorage.setItem(DISMISS_KEY, "1");
    } catch {
      // ignore storage errors
    }
  }

  return (
    <div className="md:hidden bg-white border border-slate-200/90 rounded-2xl p-3.5 shadow-xs space-y-2">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <EasyCourtsLogo size={34} className="shrink-0" />
          <div className="min-w-0">
            <div className="text-xs font-bold text-slate-900 truncate">
              Install EasyCourts App
            </div>
            <div className="text-[11px] text-slate-500 truncate">
              Quick access from your home screen
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => void handleInstall()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer"
          >
            <Download size={13} />
            <span>Install</span>
          </button>
          <button
            type="button"
            onClick={handleDismiss}
            aria-label="Dismiss install prompt"
            className="inline-flex items-center justify-center rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 p-1.5 transition-colors cursor-pointer"
          >
            <X size={14} />
          </button>
        </div>
      </div>

      {showIosTip && (
        <div className="text-[11px] text-slate-600 bg-slate-50 border border-slate-200/70 rounded-lg px-2.5 py-1.5 flex items-center gap-1.5">
          <Share size={12} className="text-slate-700 shrink-0" />
          <span>
            Tap <strong>Share</strong> in your browser menu, then{" "}
            <strong>&ldquo;Add to Home Screen&rdquo;</strong>.
          </span>
        </div>
      )}
    </div>
  );
}
