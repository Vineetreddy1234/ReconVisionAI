import type { ButtonHTMLAttributes } from "react";

import { cn } from "../../utils/cn";

type ButtonVariant = "primary" | "secondary" | "ghost";

const variantClasses: Record<ButtonVariant, string> = {
  // Brushed-silver primary, matching the logo's metal finish.
  primary:
    "bg-gradient-to-b from-zinc-50 to-zinc-300 text-zinc-950 shadow-[inset_0_1px_0_0_rgb(255_255_255/0.6),0_1px_2px_0_rgb(0_0_0/0.4)] hover:from-white hover:to-zinc-200",
  secondary: "border border-line bg-surface-strong text-zinc-100 hover:border-zinc-600 hover:bg-zinc-800",
  ghost: "text-zinc-400 hover:bg-surface hover:text-zinc-100",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
}

export default function Button({ variant = "primary", className, type = "button", ...props }: ButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        "inline-flex h-9 items-center justify-center gap-2 rounded-lg px-3.5 text-sm font-medium",
        "transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50",
        variantClasses[variant],
        className,
      )}
      {...props}
    />
  );
}
