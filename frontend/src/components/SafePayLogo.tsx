"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export interface SafePayLogoProps {
  size?: number;
  className?: string;
}

/**
 * SafePayLogo — VNPT Enterprise Blue/Cyan Shield.
 */
export function SafePayLogo({ size = 34, className }: SafePayLogoProps) {
  const uid = React.useId().replace(/:/g, "");
  const gradId = `sp-vnpt-${uid}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="SafePay Enterprise Logo"
      className={cn("shrink-0 select-none", className)}
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#002752" />
          <stop offset="55%" stopColor="#005BAA" />
          <stop offset="100%" stopColor="#00A1E4" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="44" height="44" rx="12" fill={`url(#${gradId})`} />
      <path
        d="M24 11L35 15.2V23.4C35 30.1 30.3 35.4 24 37.6C17.7 35.4 13 30.1 13 23.4V15.2L24 11Z"
        fill="rgba(255,255,255,0.16)"
        stroke="#FFFFFF"
        strokeWidth="2.1"
        strokeLinejoin="round"
      />
      <path
        d="M19.2 24.3L22.5 27.6L29.2 20.6"
        stroke="#FFFFFF"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
