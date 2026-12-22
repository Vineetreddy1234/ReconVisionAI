import { ChevronLeft, ChevronRight, RefreshCw, ShieldCheck } from "lucide-react";
import { useState } from "react";

import { useApiResource } from "../../hooks/useApiResource";
import { auditApi } from "../../services/audit";
import { AUDIT_CATEGORIES, type AuditCategory, type AuditEntry, type AuditResult } from "../../types/audit";
import { cn } from "../../utils/cn";
import { formatDateTime } from "../../utils/format";
import Badge, { type BadgeTone } from "../ui/Badge";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";

const PAGE_SIZE = 10;
const ACTOR_LABELS: Record<AuditEntry["actor"], string> = { you: "You", "another account": "Another account", unauthenticated: "Unauthenticated" };
const RESULT_TONES: Record<AuditResult, BadgeTone> = { SUCCESS: "success", DENIED: "warning", FAILED: "danger" };
const RESULTS: Array<["ALL" | AuditResult, string]> = [
  ["ALL", "All"],
  ["SUCCESS", "Success"],
  ["DENIED", "Denied"],
  ["FAILED", "Failed"],
];

/** "REPORT_DOWNLOADED" -> "Report downloaded". */
const actionLabel = (action: string) => action.charAt(0) + action.slice(1).toLowerCase().replaceAll("_", " ");

function resource(entry: AuditEntry): string {
  if (!entry.resource_type) return "—";
  return `${entry.resource_type.replaceAll("_", " ")}${entry.resource_id !== null ? ` #${entry.resource_id}` : ""}`;
}

function detailText(details: Record<string, unknown>): string {
  return Object.entries(details)
    .map(([key, value]) => `${key.replaceAll("_", " ")}: ${String(value)}`)
    .join(" · ");
}

/** The "Audit Log" tab: the investigation's append-only security/accountability trail (read-only). */
export default function AuditLogPanel({ investigationId }: { investigationId: number }) {
  const [result, setResult] = useState<"ALL" | AuditResult>("ALL");
  const [category, setCategory] = useState<AuditCategory | "">("");
  const [page, setPage] = useState(1);
  const audit = useApiResource(
    () => auditApi.list(investigationId, page, PAGE_SIZE, { result: result === "ALL" ? undefined : result, category: category || undefined }),
    [investigationId, page, result, category],
  );
  const data = audit.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <Card
      title="Audit Log"
      icon={<ShieldCheck className="size-3.5" aria-hidden />}
      actions={
        <Button variant="secondary" className="h-8 text-xs" onClick={() => void audit.reload()} disabled={audit.loading}>
          <RefreshCw className="size-3.5" aria-hidden />
          Refresh
        </Button>
      }
    >
      <div className="space-y-4">
        <p className="text-xs text-zinc-500">
          An append-only record of the actions performed on this investigation and their result (including denied
          attempts by other accounts). It cannot be edited or deleted. The Timeline tab tells the investigation's story;
          this log records who did what, for accountability.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <div role="group" aria-label="Audit result" className="inline-flex rounded-lg border border-line bg-panel p-0.5">
            {RESULTS.map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={result === key}
                onClick={() => {
                  setResult(key);
                  setPage(1);
                }}
                className={cn(
                  "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                  result === key ? "bg-surface-strong text-zinc-100" : "text-zinc-400 hover:text-zinc-200",
                )}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-xs text-zinc-400">
            Category
            <select
              aria-label="Audit category"
              value={category}
              onChange={(event) => {
                setCategory(event.target.value as AuditCategory | "");
                setPage(1);
              }}
              className="h-8 rounded-lg border border-line bg-panel px-2 text-xs text-zinc-200"
            >
              <option value="">All categories</option>
              {AUDIT_CATEGORIES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {audit.error ? (
          <ErrorState
            title="Unable to load the audit log."
            message={audit.error.message}
            action={
              <Button variant="secondary" onClick={() => void audit.reload()}>
                Retry
              </Button>
            }
          />
        ) : !data ? (
          <LoadingState message="Loading audit log..." />
        ) : data.items.length === 0 ? (
          <Notice tone="info" title={result !== "ALL" || category ? "No audit entries match this filter." : "No audit entries yet."} />
        ) : (
          <>
            <div className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-left text-sm">
                <caption className="sr-only">Audit log entries, newest first</caption>
                <thead className="bg-panel text-xs text-zinc-500">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">Time</th>
                    <th scope="col" className="px-3 py-2 font-medium">Action</th>
                    <th scope="col" className="px-3 py-2 font-medium">Result</th>
                    <th scope="col" className="px-3 py-2 font-medium">Resource</th>
                    <th scope="col" className="px-3 py-2 font-medium">Actor</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((entry) => (
                    <tr key={entry.id} className="border-t border-line align-top">
                      <td className="px-3 py-2 text-xs whitespace-nowrap text-zinc-400">{formatDateTime(entry.occurred_at)}</td>
                      <td className="px-3 py-2 text-zinc-100">
                        {actionLabel(entry.action)}
                        {Object.keys(entry.details).length > 0 && <p className="text-xs text-zinc-500">{detailText(entry.details)}</p>}
                      </td>
                      <td className="px-3 py-2">
                        <Badge tone={RESULT_TONES[entry.result]}>{entry.result.charAt(0) + entry.result.slice(1).toLowerCase()}</Badge>
                      </td>
                      <td className="px-3 py-2 text-xs text-zinc-400">{resource(entry)}</td>
                      <td className="px-3 py-2 text-xs text-zinc-400">{ACTOR_LABELS[entry.actor]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <nav className="flex flex-col items-center justify-between gap-3 sm:flex-row" aria-label="Audit log pages">
              <span className="text-xs text-zinc-500">
                Showing {(data.page - 1) * data.page_size + 1}–{Math.min(data.page * data.page_size, data.total)} of {data.total}{" "}
                {data.total === 1 ? "entry" : "entries"}
              </span>
              <div className="flex items-center gap-2">
                <Button variant="secondary" className="mr-1 h-8 px-2.5 text-xs" disabled={page <= 1 || audit.loading} onClick={() => setPage(page - 1)}>
                  <ChevronLeft className="size-3.5" aria-hidden />
                  Prev
                </Button>
                {pageNumbers(page, pages).map((number, index) =>
                  number === null ? (
                    <span key={`gap-${index}`} className="px-1 text-xs text-zinc-600" aria-hidden>
                      …
                    </span>
                  ) : (
                    <button
                      key={number}
                      type="button"
                      onClick={() => setPage(number)}
                      disabled={audit.loading}
                      aria-current={number === page ? "page" : undefined}
                      aria-label={`Page ${number}`}
                      className={
                        "grid h-8 min-w-8 place-items-center rounded-md px-2 text-xs tabular-nums transition-colors " +
                        (number === page
                          ? "bg-zinc-100 font-semibold text-zinc-950"
                          : "text-zinc-400 hover:bg-surface-strong hover:text-zinc-100")
                      }
                    >
                      {number}
                    </button>
                  ),
                )}
                <Button variant="secondary" className="ml-1 h-8 px-2.5 text-xs" disabled={page >= pages || audit.loading} onClick={() => setPage(page + 1)}>
                  Next
                  <ChevronRight className="size-3.5" aria-hidden />
                </Button>
              </div>
            </nav>
          </>
        )}
      </div>
    </Card>
  );
}

/** Page numbers to show: always the first and last, the current one with a neighbour on each side, and
 * `null` for each gap ("1 … 4 5 6 … 12"). */
function pageNumbers(current: number, total: number): (number | null)[] {
  const keep = new Set([1, total, current - 1, current, current + 1].filter((n) => n >= 1 && n <= total));
  const sorted = [...keep].sort((a, b) => a - b);
  return sorted.flatMap((n, i) => (i > 0 && n - sorted[i - 1] > 1 ? [null, n] : [n]));
}
