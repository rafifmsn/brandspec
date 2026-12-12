import React from "react";
import { tv, type VariantProps } from "tailwind-variants";

export const inputVariants = tv({
  base: [
    "w-full rounded-md border border-input bg-card text-foreground placeholder:text-muted-foreground",
    "transition-[border-color,box-shadow] outline-none ring-0 shadow-none",
    "focus:border-primary focus:ring-0 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-outline/60",
    "disabled:cursor-not-allowed disabled:opacity-50",
    "select-text",
  ],
  variants: {
    size: {
      xs: "h-6 px-2 text-[11px]",
      sm: "h-7 px-2 text-xs",
      md: "h-8 px-2.5 text-xs",
      lg: "h-9 px-3 text-sm",
    },
  },
  defaultVariants: {
    size: "sm",
  },
});

export interface InputProps
  extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "size">,
    VariantProps<typeof inputVariants> {}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, size, ...props }, ref) => (
    <input
      ref={ref}
      data-slot="input"
      className={inputVariants({ size, className })}
      {...props}
    />
  )
);
Input.displayName = "Input";
