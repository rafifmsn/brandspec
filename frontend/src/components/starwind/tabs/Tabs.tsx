import React from "react";
import { tv, type VariantProps } from "tailwind-variants";

export const tabsListVariants = tv({
  base: "inline-flex items-center rounded-lg bg-muted p-1 text-muted-foreground",
  variants: {
    variant: {
      pill: "gap-1 bg-transparent p-0",
      segmented: "grid w-full gap-1 bg-muted/90 p-1 rounded-lg border border-border",
      underline: "flex w-full rounded-none bg-transparent p-0 border-b border-border",
    },
  },
  defaultVariants: {
    variant: "segmented",
  },
});

export const tabsTriggerVariants = tv({
  base: [
    "inline-flex items-center justify-center gap-1.5 font-medium whitespace-nowrap",
    "transition-[color,background-color,border-color,box-shadow] outline-none",
    "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-outline",
    "disabled:pointer-events-none disabled:opacity-50",
  ],
  variants: {
    variant: {
      pill: [
        "h-7 px-3 rounded-md text-xs text-muted-foreground hover:text-foreground",
        "data-[state=active]:bg-accent data-[state=active]:text-accent-foreground",
      ],
      segmented: [
        "h-[26px] px-2.5 rounded-md text-xs text-muted-foreground hover:text-foreground",
        "data-[state=active]:bg-accent data-[state=active]:text-accent-foreground data-[state=active]:shadow-xs",
      ],
      underline: [
        "flex-1 h-9 px-2.5 text-xs text-muted-foreground hover:text-foreground",
        "border-b-2 border-transparent rounded-none",
        "data-[state=active]:text-foreground data-[state=active]:border-foreground",
      ],
    },
  },
  defaultVariants: {
    variant: "segmented",
  },
});

export interface TabsListProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof tabsListVariants> {}

export const TabsList: React.FC<TabsListProps> = ({ className, variant, ...props }) => (
  <div
    role="tablist"
    data-slot="tabs-list"
    className={tabsListVariants({ variant, className })}
    {...props}
  />
);

export interface TabsTriggerProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof tabsTriggerVariants> {
  active?: boolean;
}

export const TabsTrigger: React.FC<TabsTriggerProps> = ({
  className,
  variant,
  active = false,
  type = "button",
  ...props
}) => (
  <button
    type={type}
    role="tab"
    aria-selected={active}
    data-slot="tabs-trigger"
    data-state={active ? "active" : "inactive"}
    className={tabsTriggerVariants({ variant, className })}
    {...props}
  />
);
