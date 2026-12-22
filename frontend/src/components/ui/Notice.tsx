import { CircleCheck, Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../utils/cn";

type NoticeTone = "success" | "warning" | "info";

const tones: Record<NoticeTone, { box: string; icon: typeof Info; iconColor: string; title: string }> = {
  success: { box: "border-emerald-400/15 bg-emerald-400/5", icon: CircleCheck, iconColor: "text-emerald-300", title: "text-emerald-200" },
  warning: { box: "border-amber-400/15 bg-amber-400/5", icon: TriangleAlert, iconColor: "text-amber-300", title: "text-amber-200" },
  info: { box: "border-line bg-surface", icon: Info, iconColor: "text-zinc-400", title: "text-zinc-200" },
};

interface NoticeProps {
  tone: NoticeTone;
  title: string;
  children?: ReactNode;
}

/** Non-error feedback (success, duplicate warnings, guidance). Errors use ErrorState. */
export default function Notice({ tone, title, children }: NoticeProps) {
  const { box, icon: Icon, iconColor, title: titleColor } = tones[tone];
  return (
    <div className={cn("flex items-start gap-3 rounded-lg border p-3.5", box)} role="status">
      <Icon className={cn("mt-0.5 size-4 shrink-0", iconColor)} aria-hidden />
      <div className="min-w-0 flex-1">
        <p className={cn("text-sm font-medium", titleColor)}>{title}</p>
        {children && <div className="mt-0.5 text-xs text-zinc-400">{children}</div>}
      </div>
    </div>
  );
}
