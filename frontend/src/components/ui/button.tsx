import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * Stub Button component — shadcn/ui-compatible interface.
 *
 * Styled using design tokens from design-spec.yaml:
 *   - accent (#22C55E) for primary CTAs
 *   - radius-inner (8px) for corners
 */
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "outline" | "ghost";
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "default", ...props }, ref) => {
    return (
      <button
        ref={ref}
        className={cn(
          "inline-flex items-center justify-center font-bold text-sm transition-colors",
          "rounded-inner px-4 py-3 cursor-pointer",
          variant === "default" &&
            "bg-accent text-ink hover:bg-[#16A34A]",
          variant === "outline" &&
            "border border-border bg-transparent text-text hover:bg-card",
          variant === "ghost" &&
            "bg-transparent text-text-muted hover:bg-card hover:text-text",
          className
        )}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";

export { Button };
