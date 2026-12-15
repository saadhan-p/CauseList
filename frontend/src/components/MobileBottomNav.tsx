import React from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";

export interface MobileTabItem {
  key: string;
  label: string;
  icon: React.ReactNode;
  active?: boolean;
  onClick: () => void;
}

interface MobileBottomNavProps {
  items: MobileTabItem[];
}

/**
 * Fixed bottom tab bar shown only on mobile (< 768px).
 */
export function MobileBottomNav({ items }: MobileBottomNavProps) {
  return (
    <nav
      aria-label="Mobile bottom navigation"
      className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-md border-t border-slate-200 px-2 pb-[env(safe-area-inset-bottom)] shadow-[0_-4px_20px_rgba(15,23,42,0.06)]"
    >
      <div className="flex items-center justify-around h-14">
        {items.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={item.onClick}
            className={`flex flex-col items-center justify-center gap-0.5 flex-1 h-full py-1 px-1 rounded-lg transition-colors cursor-pointer bg-transparent border-0 ${
              item.active
                ? "text-slate-900 font-semibold"
                : "text-slate-400 hover:text-slate-700 font-medium"
            }`}
          >
            <span
              className={`flex items-center justify-center w-8 h-6 rounded-full transition-colors ${
                item.active ? "bg-slate-900 text-white" : "text-current"
              }`}
            >
              {item.icon}
            </span>
            <span className="text-[10px] leading-tight truncate max-w-full">
              {item.label}
            </span>
          </button>
        ))}
      </div>
    </nav>
  );
}

interface MobileHistoryButtonsProps {
  canGoBack: boolean;
  canGoForward: boolean;
  onBack: () => void;
  onForward: () => void;
}

/**
 * Compact Back / Forward navigation buttons for mobile headers (< 768px).
 */
export function MobileHistoryButtons({
  canGoBack,
  canGoForward,
  onBack,
  onForward,
}: MobileHistoryButtonsProps) {
  return (
    <div className="flex md:hidden items-center gap-1">
      <button
        type="button"
        onClick={onBack}
        disabled={!canGoBack}
        aria-label="Go back"
        className={`p-1.5 rounded-lg border transition-colors ${
          canGoBack
            ? "bg-white border-slate-200 text-slate-700 active:bg-slate-100 cursor-pointer"
            : "bg-slate-50 border-slate-100 text-slate-300 cursor-not-allowed"
        }`}
      >
        <ArrowLeft size={16} />
      </button>
      <button
        type="button"
        onClick={onForward}
        disabled={!canGoForward}
        aria-label="Go forward"
        className={`p-1.5 rounded-lg border transition-colors ${
          canGoForward
            ? "bg-white border-slate-200 text-slate-700 active:bg-slate-100 cursor-pointer"
            : "bg-slate-50 border-slate-100 text-slate-300 cursor-not-allowed"
        }`}
      >
        <ArrowRight size={16} />
      </button>
    </div>
  );
}
