import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

interface ErrorStateProps {
  title: string;
  message?: string;
  action?: ReactNode;
}

export default function ErrorState({ title, message, action }: ErrorStateProps) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-red-400/15 bg-red-400/5 p-3.5" role="alert">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-red-300" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-red-200">{title}</p>
        {message && <p className="mt-0.5 break-words font-mono text-xs text-zinc-400">{message}</p>}
      </div>
      {action}
    </div>
  );
}
