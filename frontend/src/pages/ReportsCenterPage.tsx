import { ArrowRight, FileSpreadsheet, FileText, ShieldAlert } from "lucide-react";
import { Link } from "react-router";

import InvestigationStatusBadge from "../components/InvestigationStatusBadge";
import Card from "../components/ui/Card";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";
import { useApiResource } from "../hooks/useApiResource";
import { investigationsApi } from "../services/investigations";
import { formatDateTime } from "../utils/format";

export default function ReportsCenterPage() {
  const list = useApiResource(() => investigationsApi.list(), []);
  const items = list.data?.items ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Audit Center"
        subtitle="Generate consistent PDF, JSON, XLSX, and CSV investigation packages or inspect append-only audit logs."
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <Card title="Export Formats" icon={<FileSpreadsheet className="size-3.5" aria-hidden />}>
          <p className="text-xs text-zinc-400">
            Every report format (PDF, JSON, XLSX, CSV ZIP) is rendered from one snapshot of stored investigation data so counts and findings always match.
          </p>
        </Card>
        <Card title="Append-Only Audit Trail" icon={<ShieldAlert className="size-3.5" aria-hidden />}>
          <p className="text-xs text-zinc-400">
            Every action and denied access attempt is recorded in an immutable SQLite audit table protected against edits or deletions.
          </p>
        </Card>
      </div>

      <Card title="Investigation Reports & Logs" icon={<FileText className="size-3.5" aria-hidden />}>
        {list.loading && !list.data ? (
          <LoadingState message="Loading investigations..." />
        ) : list.error ? (
          <ErrorState title="Could not load investigations" message={list.error.message} />
        ) : items.length === 0 ? (
          <p className="text-sm text-zinc-500">No investigations yet. Create one to generate reports.</p>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((inv) => (
              <li key={inv.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-zinc-100">{inv.name}</span>
                    <InvestigationStatusBadge status={inv.status} />
                  </div>
                  <p className="text-xs text-zinc-500">Created {formatDateTime(inv.created_at)}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/investigations/${inv.id}?tab=reports`}
                    className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
                  >
                    Reports
                    <ArrowRight className="size-3" />
                  </Link>
                  <Link
                    to={`/investigations/${inv.id}?tab=audit`}
                    className="inline-flex items-center gap-1 rounded-md border border-line bg-surface px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-surface-strong"
                  >
                    Audit Log
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
