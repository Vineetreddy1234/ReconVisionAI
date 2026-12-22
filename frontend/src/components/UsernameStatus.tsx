import { CircleCheck, CircleX, LoaderCircle } from "lucide-react";

import type { UsernameCheck } from "../hooks/useUsernameCheck";

/** The line under a username field: available / taken / checking. */
export default function UsernameStatus({ status }: { status: UsernameCheck }) {
  if (status === "checking") {
    return (
      <p className="-mt-2 flex items-center gap-1.5 text-xs text-zinc-500" role="status">
        <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> Checking availability...
      </p>
    );
  }
  if (status === "available") {
    return (
      <p className="-mt-2 flex items-center gap-1.5 text-xs text-emerald-300" role="status">
        <CircleCheck className="size-3.5" aria-hidden /> Username is available
      </p>
    );
  }
  if (status === "taken") {
    return (
      <p className="-mt-2 flex items-center gap-1.5 text-xs text-red-300" role="alert">
        <CircleX className="size-3.5" aria-hidden /> This username is already taken. Choose another one.
      </p>
    );
  }
  return null; // idle, invalid (the field's hint explains the rules) or a failed check (saving re-checks)
}
