import { LogOut, UserRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";

import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { cn } from "../utils/cn";

const itemClasses =
  "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm transition-colors focus:outline-none";

/** The account button at the foot of the sidebar (top bar on phones): opens Profile / Log out. */
export default function ProfileMenu() {
  const { logout } = useAuth();
  const user = useCurrentUser();
  const name = user.display_name || user.email;
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const closeOutside = (event: MouseEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [open]);

  return (
    <div ref={root} className="relative md:w-full">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account menu"
        className={cn(
          "flex w-full items-center gap-3 rounded-md p-1 text-left transition-colors hover:bg-surface-strong md:px-2 md:py-1.5",
          open && "bg-surface-strong",
        )}
      >
        <Avatar name={name} />
        <span className="hidden min-w-0 flex-1 md:block">
          <span className="block truncate text-sm font-medium text-zinc-100">{name}</span>
          {user.display_name && <span className="block truncate text-xs text-zinc-500">{user.email}</span>}
        </span>
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Account"
          className="absolute top-full right-0 z-20 mt-2 w-52 rounded-lg border border-line bg-surface p-1 shadow-xl shadow-black/40 md:top-auto md:right-0 md:bottom-full md:left-0 md:mt-0 md:mb-2 md:w-auto"
        >
          <div className="border-b border-line px-2.5 pt-1.5 pb-2 md:hidden">
            <p className="truncate text-sm font-medium text-zinc-100">{name}</p>
            <p className="truncate text-xs text-zinc-500">{user.email}</p>
          </div>
          <Link
            to="/profile"
            role="menuitem"
            onClick={() => setOpen(false)}
            className={cn(itemClasses, "text-zinc-200 hover:bg-surface-strong focus-visible:bg-surface-strong")}
          >
            <UserRound className="size-4 text-zinc-400" aria-hidden />
            Profile
          </Link>
          <button
            type="button"
            role="menuitem"
            onClick={logout}
            className={cn(itemClasses, "text-red-300 hover:bg-red-400/10 focus-visible:bg-red-400/10")}
          >
            <LogOut className="size-4" aria-hidden />
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

export function Avatar({ name, large = false }: { name: string; large?: boolean }) {
  return (
    <span
      className={cn(
        "grid shrink-0 place-items-center rounded-full bg-surface-strong font-semibold text-zinc-200 uppercase ring-1 ring-line",
        large ? "size-16 text-2xl" : "size-8 text-xs",
      )}
      aria-hidden
    >
      {name.charAt(0)}
    </span>
  );
}
