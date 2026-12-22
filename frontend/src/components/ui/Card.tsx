import type { HTMLAttributes, ReactNode } from "react";

import { cn } from "../../utils/cn";

interface CardProps extends Omit<HTMLAttributes<HTMLElement>, "title"> {
  title?: string;
  icon?: ReactNode;
  actions?: ReactNode;
}

export default function Card({ title, icon, actions, className, children, ...props }: CardProps) {
  return (
    <section
      className={cn(
        "rv-animate-in rounded-xl border border-line bg-surface/90 p-5 backdrop-blur-sm shadow-[inset_0_1px_0_0_rgb(255_255_255/0.05),0_4px_20px_0_rgb(0_0_0/0.35)] transition-colors duration-200 hover:border-zinc-700/80",
        className,
      )}
      {...props}
    >
      {(title || actions) && (
        <header className="mb-4 flex items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-zinc-100 [&>svg]:text-zinc-400">
            {icon}
            {title}
          </h2>
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}
