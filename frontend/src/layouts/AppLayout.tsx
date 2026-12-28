import { FileText, FolderSearch, Globe, LayoutDashboard, ScanFace, Search, UserCheck } from "lucide-react";
import { NavLink, Outlet } from "react-router";

import ProfileMenu from "../components/ProfileMenu";
import SystemStatusBanner from "../components/SystemStatusBanner";
import { cn } from "../utils/cn";

const navItems = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/search", label: "Universal Search", icon: Search },
  { to: "/investigations", label: "Investigations", icon: FolderSearch },
  { to: "/platforms", label: "Platforms", icon: Globe },
  { to: "/visual-lab", label: "Visual Match Lab", icon: ScanFace },
  { to: "/reports", label: "Reports Center", icon: FileText },
  { to: "/profile", label: "Account & Security", icon: UserCheck },
];

export default function AppLayout() {
  return (
    <div className="flex min-h-screen flex-col md:pl-64">
      {/* Sidebar on md+; collapses to a top bar on small screens. */}
      <aside className="sticky top-0 z-10 flex items-center gap-2 border-b border-line bg-panel/95 px-3 py-2 backdrop-blur-lg md:fixed md:inset-y-0 md:left-0 md:w-64 md:flex-col md:items-stretch md:gap-0 md:border-r md:border-b-0 md:p-0">
        <NavLink to="/dashboard" className="group flex shrink-0 items-center gap-2.5 md:h-16 md:border-b md:border-line md:px-5">
          <span className="relative grid size-8 place-items-center rounded-lg border border-emerald-500/30 bg-emerald-500/10 transition-transform duration-300 group-hover:scale-105">
            <img src={`${import.meta.env.BASE_URL}logo.png`} alt="" className="size-6 object-contain" />
          </span>
          <div className="hidden sm:block">
            <span className="block text-sm font-semibold tracking-tight text-zinc-100">ReconVision AI</span>
            <span className="flex items-center gap-1.5 text-[10px] text-emerald-400/90">
              <span className="size-1.5 rounded-full bg-emerald-400 animate-pulse" />
              OSINT Engine Online
            </span>
          </div>
        </NavLink>

        <nav className="flex flex-1 items-center gap-1 overflow-x-auto md:flex-col md:items-stretch md:px-3 md:py-4" aria-label="Main">
          <p className="hidden px-3 pb-2 text-[11px] font-medium tracking-wider text-zinc-500 uppercase md:block">Command Center</p>
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-all duration-200",
                  isActive
                    ? "bg-gradient-to-r from-emerald-500/15 to-sky-500/5 font-medium text-zinc-50 ring-1 ring-emerald-500/30 shadow-[0_0_20px_rgba(16,185,129,0.08)]"
                    : "text-zinc-400 hover:translate-x-0.5 hover:bg-surface hover:text-zinc-100",
                )
              }
            >
              <Icon className="size-4 shrink-0 transition-transform duration-200 group-hover:scale-110" aria-hidden />
              <span className="hidden sm:inline">{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="md:border-t md:border-line md:p-3">
          <ProfileMenu />
        </div>
      </aside>

      <div className="flex flex-1 flex-col">
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-8 sm:py-10">
          <div className="mb-6 empty:hidden">
            <SystemStatusBanner />
          </div>
          <Outlet />
        </main>
        <footer className="border-t border-line px-4 py-4 text-center text-xs text-zinc-500">
          For authorized investigations only. Results are leads that require human verification.
        </footer>
      </div>
    </div>
  );
}
