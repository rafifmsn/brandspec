import React from "react";
import { tv, type VariantProps } from "tailwind-variants";

export const textareaVariants = tv({
  base: [
    "w-full rounded-md border border-input bg-card text-foreground placeholder:text-muted-foreground",
    "transition-[border-color,box-shadow] outline-none ring-0 shadow-none resize-y",
    "focus:border-primary focus:ring-0 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-outline/60",
    "disabled:cursor-not-allowed disabled:opacity-50",
    "select-text",
  ],
  variants: {
    size: {
      sm: "px-2 py-1.5 text-[11px] leading-relaxed",
      md: "px-2.5 py-2 text-xs leading-relaxed",
      lg: "px-3 py-2.5 text-sm leading-relaxed",
    },
  },
  defaultVariants: {
    size: "sm",
  },
});

export interface TextareaProps
  extends React.TextareaHTMLAttributes<HTMLTextAreaElement>,
    VariantProps<typeof textareaVariants> {}

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, size, ...props }, ref) => (
    <textarea
      ref={ref}
      data-slot="textarea"
      className={textareaVariants({ size, className })}
      {...props}
    />
  )
);
Textarea.displayName = "Textarea";
