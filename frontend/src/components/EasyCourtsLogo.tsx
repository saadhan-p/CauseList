import { useId } from "react";

interface EasyCourtsLogoProps {
  size?: number;
  className?: string;
}

export function EasyCourtsLogo({ size = 28, className = "" }: EasyCourtsLogoProps) {
  const uid = useId().replace(/:/g, "");
  const gradId = `ec-dome-${uid}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-label="EasyCourts Logo"
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop stopColor="#4C0519" />
          <stop offset="1" stopColor="#0F172A" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill={`url(#${gradId})`} />
      <path d="M32 10V15" stroke="#FBBF24" strokeWidth="2.8" strokeLinecap="round" />
      <path d="M21 27C21 20.5 25.9 15 32 15C38.1 15 43 20.5 43 27H21Z" fill="#FEF3C7" />
      <rect x="17" y="29" width="30" height="3.5" rx="1.75" fill="#F59E0B" />
      <rect x="19" y="34" width="4.5" height="12" rx="1.5" fill="#F8FAFC" />
      <rect x="29.75" y="34" width="4.5" height="12" rx="1.5" fill="#F8FAFC" />
      <rect x="40.5" y="34" width="4.5" height="12" rx="1.5" fill="#F8FAFC" />
      <rect x="14" y="48" width="36" height="4.5" rx="2.25" fill="#F59E0B" />
    </svg>
  );
}
