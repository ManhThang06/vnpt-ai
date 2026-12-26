import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold tracking-wide transition-colors",
  {
    variants: {
      variant: {
        green: "bg-lane-green-bg text-lane-green border border-lane-green-border",
        amber: "bg-lane-amber-bg text-lane-amber border border-lane-amber-border",
        red: "bg-lane-red-bg text-lane-red border border-lane-red-border",
        blue: "bg-vnpt-ice text-vnpt-blue dark:text-sky-300 border border-blue-200 dark:border-sky-800",
        outline: "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700",
      },
    },
    defaultVariants: {
      variant: "outline",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
