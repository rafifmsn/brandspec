import React from "react";
import { tv, type VariantProps } from "tailwind-variants";

export const buttonVariants = tv({
  base: [
    "inline-flex items-center justify-center gap-1.5 rounded-md font-medium whitespace-nowrap",
    "transition-[color,background-color,border-color,box-shadow] outline-none",
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline",
    "disabled:pointer-events-none disabled:opacity-45",
    "[&_svg]:pointer-events-none [&_svg]:shrink-0",
  ],
  variants: {
    variant: {
      default: "bg-primary text-primary-foreground hover:bg-primary/90",
      primary: "bg-primary text-primary-foreground hover:bg-primary/90",
      secondary: "bg-card text-foreground border border-border hover:bg-secondary hover:border-input",
      accent: "bg-accent text-accent-foreground border border-input hover:bg-accent/90",
      outline: "border border-input bg-transparent text-foreground hover:bg-accent hover:text-accent-foreground",
      ghost: "bg-transparent text-muted-foreground hover:bg-secondary hover:text-foreground",
      info: "bg-info text-info-foreground hover:bg-info/90",
      success: "bg-success text-success-foreground hover:bg-success/90",
      warning: "bg-warning text-warning-foreground hover:bg-warning/90",
      error: "bg-error text-error-foreground hover:bg-error/90",
    },
    size: {
      xs: "h-7 px-2.5 text-[11px] rounded-md",
      sm: "h-7 px-3 text-xs rounded-md",
      md: "h-8 px-3.5 text-xs rounded-md",
      lg: "h-9 px-4 text-sm rounded-lg",
      icon: "size-8 rounded-md",
      "icon-sm": "size-7 rounded-md",
      "icon-xs": "size-6 rounded-md",
    },
  },
  defaultVariants: {
    variant: "default",
    size: "sm",
  },
});

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      data-slot="button"
      className={buttonVariants({ variant, size, className })}
      {...props}
    />
  )
);
Button.displayName = "Button";
