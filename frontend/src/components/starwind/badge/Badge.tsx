import React from "react";
import { tv, type VariantProps } from "tailwind-variants";

export const badgeVariants = tv({
  base: [
    "inline-flex items-center justify-center gap-1.5 rounded-md font-medium whitespace-nowrap",
    "transition-[color,background-color,border-color]",
  ],
  variants: {
    variant: {
      default: "bg-primary text-primary-foreground",
      primary: "bg-primary text-primary-foreground",
      secondary: "bg-card text-muted-foreground border border-border",
      outline: "border border-border bg-transparent text-muted-foreground",
      ghost: "bg-muted text-muted-foreground",
      info: "bg-info/15 text-info border border-info/25",
      success: "bg-success/15 text-success border border-success/25",
      warning: "bg-warning/15 text-warning border border-warning/25",
      error: "bg-error/15 text-error border border-error/25",
    },
    size: {
      sm: "h-5 px-2 text-[10px]",
      md: "h-7 px-2.5 text-[11px]",
      lg: "h-8 px-3 text-xs",
    },
  },
  defaultVariants: {
    variant: "secondary",
    size: "md",
  },
});

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export const Badge: React.FC<BadgeProps> = ({ className, variant, size, ...props }) => (
  <span data-slot="badge" className={badgeVariants({ variant, size, className })} {...props} />
);
