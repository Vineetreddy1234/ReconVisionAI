import { LoaderCircle } from "lucide-react";

export default function LoadingState({ message = "Loading..." }: { message?: string }) {
  return (
    <div className="flex items-center gap-2.5 py-2 text-sm text-zinc-400" role="status" aria-live="polite">
      <LoaderCircle className="size-4 animate-spin" aria-hidden />
      {message}
    </div>
  );
}
