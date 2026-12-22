import { ChevronRight, FolderSearch, Plus, Search, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import InvestigationStatusBadge from "../components/InvestigationStatusBadge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import ConfirmDialog from "../components/ui/ConfirmDialog";
import ErrorState from "../components/ui/ErrorState";
import { TextAreaField, TextField } from "../components/ui/Field";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";
import { useApiResource } from "../hooks/useApiResource";
import { investigationsApi } from "../services/investigations";
import type { Investigation } from "../types/investigation";
import { errorText, formatDateTime, formatRelative } from "../utils/format";

export default function InvestigationsPage() {
  const { data, error, loading, reload } = useApiResource(() => investigationsApi.list(), []);
  const [searchParams] = useSearchParams();
  // ?new=1 (the dashboard's "New Investigation") opens the form straight away.
  const [creating, setCreating] = useState(searchParams.get("new") === "1");
  const [query, setQuery] = useState("");
  const [toDelete, setToDelete] = useState<Investigation | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const needle = query.trim().toLowerCase();
  // ponytail: filters the loaded page only; move to a server-side ?q= when lists outgrow one page.
  const visible = data?.items.filter((item) => item.name.toLowerCase().includes(needle)) ?? [];

  async function confirmDelete() {
    if (!toDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await investigationsApi.remove(toDelete.id);
      setToDelete(null);
      await reload();
    } catch (err) {
      setDeleteError(errorText(err));
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Investigations"
        subtitle="Manage your investigations. Only you can see them."
        actions={
          !creating && (
            <Button onClick={() => setCreating(true)}>
              <Plus className="size-4" aria-hidden />
              New Investigation
            </Button>
          )
        }
      />

      {creating && <CreateInvestigationForm onCancel={() => setCreating(false)} />}

      <Card className="overflow-hidden p-0!">
        {loading && !data ? (
          <div className="p-5">
            <LoadingState message="Loading investigations..." />
          </div>
        ) : error ? (
          <div className="p-5">
            <ErrorState
              title="Could not load investigations"
              message={error.message}
              action={
                <Button variant="secondary" onClick={() => void reload()}>
                  Retry
                </Button>
              }
            />
          </div>
        ) : data && data.items.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-5 py-12 text-center">
            <FolderSearch className="size-8 text-zinc-500" aria-hidden />
            <p className="text-sm text-zinc-300">No investigations yet</p>
            <p className="text-xs text-zinc-500">Create one to start adding usernames.</p>
          </div>
        ) : (
          data && (
            <>
              <div className="border-b border-line p-3">
                <label className="relative block">
                  <span className="sr-only">Search investigations</span>
                  <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-zinc-500" aria-hidden />
                  <input
                    type="search"
                    placeholder="Search investigations..."
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    className="h-9 w-full rounded-lg border border-line bg-panel pr-3 pl-9 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-zinc-500 focus:outline-none"
                  />
                </label>
              </div>
              {visible.length === 0 ? (
                <p className="px-5 py-10 text-center text-sm text-zinc-500">No investigations match "{query}".</p>
              ) : (
                <ul className="divide-y divide-line">
                  {visible.map((item) => (
                    <li key={item.id} className="group flex items-center transition-colors hover:bg-surface-strong/60">
                      <Link to={`/investigations/${item.id}`} className="flex min-w-0 flex-1 items-center gap-4 py-3.5 pl-4">
                        <span className="grid size-10 shrink-0 place-items-center rounded-lg border border-line bg-panel text-zinc-400">
                          <FolderSearch className="size-5" aria-hidden />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-medium text-zinc-100">{item.name}</span>
                          <span className="block truncate text-xs text-zinc-500">
                            Created {formatDateTime(item.created_at)} · Updated {formatRelative(item.updated_at)}
                          </span>
                        </span>
                        <InvestigationStatusBadge status={item.status} />
                      </Link>
                      <button
                        type="button"
                        onClick={() => {
                          setDeleteError(null);
                          setToDelete(item);
                        }}
                        aria-label={`Delete ${item.name}`}
                        title="Delete investigation"
                        className="mx-2 grid size-8 shrink-0 place-items-center rounded-md text-zinc-500 transition-colors hover:bg-red-400/10 hover:text-red-300"
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </button>
                      <Link to={`/investigations/${item.id}`} tabIndex={-1} aria-hidden className="py-3.5 pr-4">
                        <ChevronRight className="size-4 shrink-0 text-zinc-600 transition-colors group-hover:text-zinc-300" />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )
        )}
      </Card>
      <ConfirmDialog
        open={toDelete !== null}
        title="Delete investigation?"
        confirmLabel="Delete investigation"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setToDelete(null)}
      >
        <span className="font-medium text-zinc-200">{toDelete?.name}</span> and all of its usernames, OSINT results,
        images and face data will be permanently deleted. This cannot be undone.
      </ConfirmDialog>
      {data && data.total > data.items.length && (
        <p className="text-xs text-zinc-500">
          Showing {data.items.length} of {data.total}.
        </p>
      )}
    </div>
  );
}

function CreateInvestigationForm({ onCancel }: { onCancel: () => void }) {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await investigationsApi.create({ name: name.trim(), description: description.trim() || null });
      navigate(`/investigations/${created.id}`);
    } catch (err) {
      setError(errorText(err));
      setSubmitting(false);
    }
  }

  return (
    <Card title="New investigation">
      <form className="space-y-4" onSubmit={handleSubmit}>
        {error && <ErrorState title="Could not create investigation" message={error} />}
        <TextField label="Name" required maxLength={200} autoFocus value={name} onChange={(e) => setName(e.target.value)} />
        <TextAreaField
          label="Description (optional)"
          maxLength={5000}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onCancel} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting || !name.trim()}>
            {submitting ? "Creating..." : "Create"}
          </Button>
        </div>
      </form>
    </Card>
  );
}
