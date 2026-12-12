import React from "react";
import { tv, type VariantProps } from "tailwind-variants";

export const cardVariants = tv({
  base: "rounded-lg border border-border bg-card text-card-foreground",
  variants: {
    variant: {
      default: "bg-card",
      popover: "bg-popover text-popover-foreground shadow-xl",
      sidebar: "bg-sidebar/95 text-sidebar-foreground backdrop-blur-md shadow-xl",
    },
  },
  defaultVariants: {
    variant: "default",
  },
});

export interface CardProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof cardVariants> {}

export const Card: React.FC<CardProps> = ({ className, variant, ...props }) => (
  <div data-slot="card" className={cardVariants({ variant, className })} {...props} />
);
