import { ArrowRight, AtSign, ChevronRight, FolderSearch, Images, Plus, Radar, ScanFace, Search, Sparkles, UserSearch } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import InvestigationStatusBadge from "../components/InvestigationStatusBadge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";
import { useApiResource } from "../hooks/useApiResource";
import { useCurrentUser } from "../hooks/useAuth";
import { dashboardApi } from "../services/investigations";
import { INVESTIGATION_STATUSES, type InvestigationStatus } from "../types/investigation";
import { cn } from "../utils/cn";
import { formatRelative, titleCase } from "../utils/format";

const statusBar: Record<InvestigationStatus, string> = {
  DRAFT: "bg-zinc-500",
  ACTIVE: "bg-emerald-400",
  COMPLETED: "bg-sky-400",
  ARCHIVED: "bg-zinc-700",
};

export default function DashboardPage() {
  const user = useCurrentUser();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useApiResource(() => dashboardApi.get(), []);
  const greeting = user.first_name || user.display_name;

  const newButton = (
    <Button onClick={() => navigate("/investigations?new=1")}>
      <Plus className="size-4" aria-hidden />
      New Investigation
    </Button>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title={greeting ? `Welcome back, ${greeting}` : "Command Center"}
        subtitle="Multi-platform OSINT discovery, local YuNet/SFace visual intelligence, and evidence correlation."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={() => navigate("/search")}>
              <Search className="size-4" aria-hidden />
              Universal Search
            </Button>
            {data && data.investigations > 0 && newButton}
          </div>
        }
      />

      <div className="rv-animate-in rv-cyber-grid relative overflow-hidden rounded-xl border border-emerald-500/20 bg-gradient-to-r from-emerald-500/10 via-surface to-sky-500/10 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <span className="rv-pulse-glow grid size-11 shrink-0 place-items-center rounded-xl border border-emerald-500/40 bg-emerald-500/15 text-emerald-300">
              <Radar className="size-5" aria-hidden />
            </span>
            <div>
              <p className="flex items-center gap-2 text-sm font-semibold text-zinc-100">
                ReconVision AI Intelligence Hub
                <span className="rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
                  10 Platforms Ready
                </span>
              </p>
              <p className="mt-0.5 text-xs text-zinc-400">
                Search any username across social &amp; developer platforms, inspect faces locally, and export verified reports.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              to="/search"
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-200 transition-all hover:bg-emerald-500/25"
            >
              <Sparkles className="size-3.5" />
              Launch Universal Search
            </Link>
            <Link
              to="/visual-lab"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-panel/80 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-all hover:border-zinc-600 hover:bg-surface-strong"
            >
              <ScanFace className="size-3.5" />
              Visual Match Lab
            </Link>
          </div>
        </div>
      </div>

      {loading && !data ? (
        <LoadingState message="Loading your dashboard..." />
      ) : error || !data ? (
        <ErrorState
          title="Could not load the dashboard"
          message={error?.message}
          action={
            <Button variant="secondary" onClick={() => void reload()}>
              Retry
            </Button>
          }
        />
      ) : data.investigations === 0 ? (
        <Card className="flex flex-col items-center gap-3 py-14 text-center">
          <span className="grid size-12 place-items-center rounded-xl border border-line bg-panel text-zinc-400">
            <FolderSearch className="size-6" aria-hidden />
          </span>
          <div>
            <p className="font-medium text-zinc-100">Start your first investigation</p>
            <p className="mt-1 text-sm text-zinc-500">Add usernames and images, then run OSINT discovery and face analysis.</p>
          </div>
          {newButton}
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat className="rv-stagger-1" icon={<FolderSearch className="size-4" />} label="Investigations" value={data.investigations}>
              {data.by_status.ACTIVE} active
            </Stat>
            <Stat className="rv-stagger-2" icon={<AtSign className="size-4" />} label="Usernames" value={data.usernames}>
              across all investigations
            </Stat>
            <Stat className="rv-stagger-3" icon={<UserSearch className="size-4" />} label="Profiles found" value={data.profiles_found}>
              by OSINT discovery
            </Stat>
            <Stat className="rv-stagger-4" icon={<Images className="size-4" />} label="Images" value={data.images}>
              <ScanFace className="mr-1 inline size-3.5 align-[-2px]" aria-hidden />
              {data.faces} {data.faces === 1 ? "face" : "faces"} detected
            </Stat>
          </div>

          <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Card
              title="Recent investigations"
              icon={<FolderSearch className="size-4" aria-hidden />}
              className="overflow-hidden"
              actions={
                <Link to="/investigations" className="flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-100">
                  View all
                  <ArrowRight className="size-3.5" aria-hidden />
                </Link>
              }
            >
              <ul className="-mx-5 -mb-5 divide-y divide-line border-t border-line">
                {data.recent.map((item) => (
                  <li key={item.id}>
                    <Link
                      to={`/investigations/${item.id}`}
                      className="group flex items-center gap-3 px-5 py-3 transition-colors hover:bg-surface-strong/60"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-zinc-100">{item.name}</span>
                        <span className="block text-xs text-zinc-500">Updated {formatRelative(item.updated_at)}</span>
                      </span>
                      <InvestigationStatusBadge status={item.status} />
                      <ChevronRight className="size-4 shrink-0 text-zinc-600 group-hover:text-zinc-300" aria-hidden />
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>

            <Card title="By status">
              <ul className="space-y-4">
                {INVESTIGATION_STATUSES.map((status) => {
                  const count = data.by_status[status];
                  return (
                    <li key={status}>
                      <div className="mb-1.5 flex items-center justify-between text-sm">
                        <span className="text-zinc-300">{titleCase(status)}</span>
                        <span className="tabular-nums text-zinc-100">{count}</span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-panel">
                        <div
                          className={cn("h-full rounded-full transition-all duration-700 ease-out", statusBar[status])}
                          style={{ width: `${(count / data.investigations) * 100}%` }}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

function Stat({
  icon,
  label,
  value,
  className,
  children,
}: {
  icon: ReactNode;
  label: string;
  value: number;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Card
      className={cn(
        "p-4 transition-all duration-300 hover:-translate-y-0.5 hover:border-emerald-500/30 hover:shadow-[0_8px_24px_rgba(16,185,129,0.08)]",
        className,
      )}
    >
      <div className="flex items-center justify-between text-zinc-500">
        <span className="text-xs">{label}</span>
        <span className="rounded-md bg-panel p-1.5 text-emerald-400/80" aria-hidden>
          {icon}
        </span>
      </div>
      <p className="mt-2 text-3xl font-semibold tabular-nums text-zinc-50">{value}</p>
      <p className="mt-1 truncate text-xs text-zinc-500">{children}</p>
    </Card>
  );
}
