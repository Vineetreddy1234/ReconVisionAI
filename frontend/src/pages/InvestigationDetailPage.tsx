import { ArrowLeft, ArrowRight, AtSign, ChevronRight, FileText, Pencil, Trash2 } from "lucide-react";
import { type FormEvent, lazy, type ReactNode, Suspense, useCallback, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import CorrelationPanel from "../components/investigation/CorrelationPanel";
import EvidencePanel from "../components/investigation/EvidencePanel";
import ImagesPanel from "../components/investigation/ImagesPanel";
import InvestigationTimeline from "../components/investigation/InvestigationTimeline";
import AuditLogPanel from "../components/investigation/AuditLogPanel";
import ReportsPanel from "../components/investigation/ReportsPanel";
import OSINTPanel from "../components/investigation/OSINTPanel";
import PlatformMatrixPanel from "../components/investigation/PlatformMatrixPanel";
import ProfilesGalleryPanel from "../components/investigation/ProfilesGalleryPanel";
import UsernameInputForm from "../components/investigation/UsernameInputForm";
import UsernameInputList from "../components/investigation/UsernameInputList";
import InvestigationStatusBadge from "../components/InvestigationStatusBadge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import ConfirmDialog from "../components/ui/ConfirmDialog";
import ErrorState from "../components/ui/ErrorState";
import { SelectField, TextAreaField, TextField } from "../components/ui/Field";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";
import { useApiResource } from "../hooks/useApiResource";
import { inputsApi } from "../services/inputs";
import { investigationsApi } from "../services/investigations";
import { osintApi } from "../services/osint";
import {
  INVESTIGATION_STATUSES,
  type Investigation,
  type InvestigationInput,
  type InvestigationStatus,
} from "../types/investigation";
import { cn } from "../utils/cn";
import { errorText, formatDateTime, formatRelative, titleCase } from "../utils/format";

// React Flow is large; load the graph only when the Analysis > Graph view opens.
const InvestigationGraph = lazy(() => import("../components/investigation/InvestigationGraph"));

const TABS = [
  { key: "overview", label: "Overview" },
  { key: "osint", label: "Usernames & Discovery" },
  { key: "platforms", label: "Platform Matrix" },
  { key: "profiles", label: "Discovered Profiles" },
  { key: "images", label: "Images" },
  { key: "faces", label: "Face Detection" },
  { key: "similarity", label: "Visual Similarity" },
  { key: "evidence", label: "Evidence" },
  { key: "correlations", label: "Correlations" },
  { key: "graph", label: "Graph" },
  { key: "timeline", label: "Timeline" },
  { key: "reports", label: "Reports" },
  { key: "audit", label: "Audit Log" },
] as const;
type Tab = (typeof TABS)[number]["key"];

/** The investigation workspace, as 13 dedicated tabs. The active tab lives in the URL, so links and Back work. */
export default function InvestigationDetailPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const rawTab = params.get("tab");
  const rawView = params.get("view");
  const resolvedTab =
    rawTab === "analysis"
      ? rawView === "correlations" || rawView === "graph" || rawView === "evidence"
        ? rawView
        : "evidence"
      : rawTab;
  const tab: Tab = TABS.some((t) => t.key === resolvedTab) ? (resolvedTab as Tab) : "overview";
  const open = (next: Tab) => setParams({ tab: next });

  const investigation = useApiResource(() => investigationsApi.get(id), [id]);
  const inputs = useApiResource(() => inputsApi.list(id), [id]);
  const discovery = useApiResource(() => osintApi.status(id), [id]);
  const profiles = useApiResource(() => osintApi.profiles(id), [id]);
  const [editing, setEditing] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [removingId, setRemovingId] = useState<number | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const [toRemove, setToRemove] = useState<InvestigationInput | null>(null);
  // Bumped when a username is removed: clears the "Added" and "Discovery finished" notices, now out of date.
  const [removals, setRemovals] = useState(0);
  const [imagesVersion, setImagesVersion] = useState(0);
  const [evidenceVersion, setEvidenceVersion] = useState(0);
  // Bumped by input and discovery changes; the graph and timeline also reload on image/evidence changes.
  const [workspaceVersion, setWorkspaceVersion] = useState(0);
  const [graphFocus, setGraphFocus] = useState<{ nodeId: string; token: number } | null>(null);

  const { reload: reloadInvestigation } = investigation;
  const { reload: reloadInputs } = inputs;
  const { reload: reloadDiscovery } = discovery;
  const { reload: reloadProfiles } = profiles;
  // Inputs and discovery change the investigation's status, the input states and the OSINT results
  // (removing a username removes its results), and discovery refreshes evidence: reload them together.
  const refreshWorkspace = useCallback(() => {
    setWorkspaceVersion((version) => version + 1);
    setEvidenceVersion((version) => version + 1);
    return Promise.all([reloadInvestigation(), reloadInputs(), reloadDiscovery(), reloadProfiles()]);
  }, [reloadInvestigation, reloadInputs, reloadDiscovery, reloadProfiles]);

  async function handleDelete(target: Investigation) {
    setDeleting(true);
    setDeleteError(null);
    try {
      await investigationsApi.remove(target.id);
      navigate("/investigations", { replace: true });
    } catch (err) {
      setDeleteError(errorText(err));
      setDeleting(false);
    }
  }

  async function handleRemoveInput(input: InvestigationInput) {
    setRemovingId(input.id);
    setRemoveError(null);
    try {
      await inputsApi.remove(id, input.id);
      setToRemove(null);
      setRemovals((count) => count + 1);
      await refreshWorkspace(); // its evidence and correlations are removed with it
    } catch (err) {
      setRemoveError(errorText(err));
    } finally {
      setRemovingId(null);
    }
  }

  const backLink = (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm text-zinc-500">
      <Link to="/investigations" className="grid size-7 shrink-0 place-items-center rounded-md text-zinc-400 hover:bg-surface-strong hover:text-zinc-100" aria-label="Back to investigations">
        <ArrowLeft className="size-4" aria-hidden />
      </Link>
      <Link to="/investigations" className="hover:text-zinc-200">
        Investigations
      </Link>
      {investigation.data && (
        <>
          <ChevronRight className="size-3.5 shrink-0" aria-hidden />
          <span className="truncate text-zinc-300" aria-current="page">{investigation.data.name}</span>
        </>
      )}
    </nav>
  );

  if (investigation.loading && !investigation.data) return <LoadingState message="Loading investigation..." />;
  if (investigation.error || !investigation.data) {
    return (
      <div className="space-y-4">
        {backLink}
        <ErrorState
          title={investigation.error?.status === 404 ? "Investigation not found" : "Could not load investigation"}
          message={
            investigation.error?.status === 404
              ? "It may have been deleted, or it is not one of your investigations."
              : investigation.error?.message
          }
        />
      </div>
    );
  }

  const data = investigation.data;
  const usernameCount = inputs.data?.length ?? 0;
  const imagesChanged = () => {
    setImagesVersion((version) => version + 1);
    return reloadInvestigation();
  };

  return (
    <div className="space-y-6">
      {backLink}
      <PageHeader
        title={data.name}
        badge={<InvestigationStatusBadge status={data.status} />}
        subtitle={`Created ${formatDateTime(data.created_at)} · Updated ${formatRelative(data.updated_at)}`}
        actions={
          !editing && (
            <>
              <Button
                variant="secondary"
                onClick={() => {
                  open("overview");
                  setEditing(true);
                }}
              >
                <Pencil className="size-4" aria-hidden />
                Edit
              </Button>
              <Button
                variant="secondary"
                className="text-red-300 hover:border-red-400/40 hover:text-red-200"
                onClick={() => {
                  setDeleteError(null);
                  setConfirmingDelete(true);
                }}
              >
                <Trash2 className="size-4" aria-hidden />
                Delete
              </Button>
            </>
          )
        }
      />
      <ConfirmDialog
        open={confirmingDelete}
        title="Delete investigation?"
        confirmLabel="Delete investigation"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void handleDelete(data)}
        onCancel={() => setConfirmingDelete(false)}
      >
        <span className="font-medium text-zinc-200">{data.name}</span> and all of its usernames, OSINT results, images
        and face data will be permanently deleted. This cannot be undone.
      </ConfirmDialog>

      <TabBar
        label="Investigation sections"
        items={TABS.map((t) => ({
          ...t,
          count:
            t.key === "osint"
              ? usernameCount
              : t.key === "profiles"
                ? (profiles.data?.total ?? 0)
                : t.key === "platforms"
                  ? (discovery.data?.checks.length ?? 0)
                  : undefined,
        }))}
        active={tab}
        onSelect={(key) => open(key)}
      />

      {tab === "overview" &&
        (editing ? (
          <EditInvestigationForm
            investigation={data}
            onCancel={() => setEditing(false)}
            onSaved={(updated) => {
              investigation.setData(updated);
              setEditing(false);
              void reloadDiscovery(); // status affects whether discovery is allowed
            }}
          />
        ) : (
          <Overview
            investigation={data}
            usernames={usernameCount}
            profilesFound={discovery.data?.profiles_found ?? 0}
            searched={discovery.data?.searched_inputs ?? 0}
            onOpen={open}
          />
        ))}

      {tab === "osint" && (
        <div className="space-y-6">
          <Card title="Usernames" icon={<AtSign className="size-3.5" aria-hidden />}>
            <UsernameInputForm key={removals} investigationId={id} onAdded={() => void refreshWorkspace()} />
            <div className="mt-5 border-t border-line pt-4">
              <ConfirmDialog
                open={toRemove !== null}
                title="Remove username?"
                confirmLabel="Remove username"
                busyLabel="Removing..."
                busy={removingId !== null}
                error={removeError}
                onConfirm={() => toRemove && void handleRemoveInput(toRemove)}
                onCancel={() => setToRemove(null)}
              >
                <span className="font-mono text-zinc-200">@{toRemove?.input_value}</span> and its OSINT results, evidence
                and correlations will be removed from this investigation.
              </ConfirmDialog>
              {inputs.loading && !inputs.data ? (
                <LoadingState message="Loading usernames..." />
              ) : inputs.error ? (
                <ErrorState
                  title="Could not load usernames"
                  message={inputs.error.message}
                  action={
                    <Button variant="secondary" onClick={() => void reloadInputs()}>
                      Retry
                    </Button>
                  }
                />
              ) : (
                <UsernameInputList inputs={inputs.data ?? []} removingId={removingId} onRemove={(input) => {
                    setRemoveError(null);
                    setToRemove(input);
                  }} />
              )}
            </div>
          </Card>
          <OSINTPanel
            investigationId={id}
            investigationStatus={data.status}
            discovery={discovery}
            profiles={profiles}
            onDiscovered={refreshWorkspace}
            removals={removals}
          />
        </div>
      )}

      {tab === "platforms" && <PlatformMatrixPanel discovery={discovery} />}

      {tab === "profiles" && <ProfilesGalleryPanel profiles={profiles} />}

      {tab === "images" && <ImagesPanel investigationId={id} investigationStatus={data.status} onChanged={imagesChanged} />}

      {tab === "faces" && <ImagesPanel investigationId={id} investigationStatus={data.status} onChanged={imagesChanged} focus="faces" />}

      {tab === "similarity" && <ImagesPanel investigationId={id} investigationStatus={data.status} onChanged={imagesChanged} focus="similarity" />}

      {tab === "evidence" && (
        <EvidencePanel
          investigationId={id}
          investigationStatus={data.status}
          // Deleting images removes their evidence (and correlations) on the server too.
          version={evidenceVersion + imagesVersion}
          onProcessed={() => setEvidenceVersion((version) => version + 1)}
        />
      )}

      {tab === "correlations" && (
        <CorrelationPanel investigationId={id} investigationStatus={data.status} version={evidenceVersion + imagesVersion} />
      )}

      {tab === "graph" && (
        <Suspense fallback={<LoadingState message="Loading investigation graph..." />}>
          <InvestigationGraph investigationId={id} version={workspaceVersion + imagesVersion + evidenceVersion} focus={graphFocus} />
        </Suspense>
      )}

      {tab === "timeline" && (
        <InvestigationTimeline
          investigationId={id}
          investigationStatus={data.status}
          version={workspaceVersion + imagesVersion + evidenceVersion}
          onShowInGraph={(nodeId) => {
            setGraphFocus((current) => ({ nodeId, token: (current?.token ?? 0) + 1 }));
            open("graph");
          }}
        />
      )}

      {tab === "reports" && <ReportsPanel investigationId={id} />}

      {tab === "audit" && <AuditLogPanel investigationId={id} />}
    </div>
  );
}

function TabBar<K extends string>({
  label,
  items,
  active,
  onSelect,
  small = false,
}: {
  label: string;
  items: ReadonlyArray<{ key: K; label: string; count?: number }>;
  active: K;
  onSelect: (key: K) => void;
  small?: boolean;
}) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className={cn("flex gap-1 overflow-x-auto overflow-y-hidden", small ? "w-fit rounded-lg border border-line bg-panel p-1" : "border-b border-line")}
    >
      {items.map((item) => {
        const selected = item.key === active;
        return (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onSelect(item.key)}
            className={cn(
              "flex shrink-0 items-center gap-2 text-sm whitespace-nowrap transition-colors",
              small
                ? cn("rounded-md px-3 py-1.5", selected ? "bg-surface-strong font-medium text-zinc-50" : "text-zinc-400 hover:text-zinc-100")
                : cn(
                    "-mb-px border-b-2 px-3 py-2.5",
                    selected ? "border-zinc-100 font-medium text-zinc-50" : "border-transparent text-zinc-400 hover:text-zinc-100",
                  ),
            )}
          >
            {item.label}
            {item.count !== undefined && item.count > 0 && (
              <span className="rounded-full bg-surface-strong px-1.5 text-[11px] tabular-nums text-zinc-300">{item.count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}

interface OverviewProps {
  investigation: Investigation;
  usernames: number;
  profilesFound: number;
  searched: number;
  onOpen: (tab: Tab) => void;
}

function Overview({ investigation, usernames, profilesFound, searched, onOpen }: OverviewProps) {
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div className="space-y-6">
        <Card title="Description" icon={<FileText className="size-3.5" aria-hidden />}>
          <p className="text-sm whitespace-pre-wrap text-zinc-300">{investigation.description || "No description."}</p>
        </Card>
        <Card title="Where to go next">
          <ul className="-mx-5 -mb-5 divide-y divide-line border-t border-line">
            <NextStep onClick={() => onOpen("osint")} title="Usernames & Discovery" done={usernames > 0}>
              {usernames === 0
                ? "Add the usernames to investigate, then run OSINT discovery."
                : `${usernames} ${usernames === 1 ? "username" : "usernames"}, ${searched} searched, ${profilesFound} ${profilesFound === 1 ? "profile" : "profiles"} found.`}
            </NextStep>
            <NextStep onClick={() => onOpen("platforms")} title="Platform Matrix">
              Inspect platform-by-platform discovery status, timing, and availability.
            </NextStep>
            <NextStep onClick={() => onOpen("images")} title="Images & Face Detection">
              Upload images, inspect YuNet face detections, and run SFace similarity matching.
            </NextStep>
            <NextStep onClick={() => onOpen("evidence")} title="Evidence & Correlations">
              Review the evidence, correlations, and graph built from your results.
            </NextStep>
          </ul>
        </Card>
      </div>
      <Card title="Details">
        <dl className="space-y-4">
          <Detail label="Status">{titleCase(investigation.status)}</Detail>
          <Detail label="Created">{formatDateTime(investigation.created_at)}</Detail>
          <Detail label="Last updated">{formatDateTime(investigation.updated_at)}</Detail>
          <Detail label="Completed">{formatDateTime(investigation.completed_at)}</Detail>
        </dl>
      </Card>
    </div>
  );
}

function NextStep({ title, children, onClick, done }: { title: string; children: ReactNode; onClick: () => void; done?: boolean }) {
  return (
    <li>
      <button type="button" onClick={onClick} className="group flex w-full items-center gap-3 px-5 py-3 text-left transition-colors hover:bg-surface-strong/60">
        <span className={cn("size-2 shrink-0 rounded-full", done ? "bg-emerald-400" : "bg-zinc-600")} aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium text-zinc-100">{title}</span>
          <span className="block text-xs text-zinc-500">{children}</span>
        </span>
        <ArrowRight className="size-4 shrink-0 text-zinc-600 group-hover:text-zinc-300" aria-hidden />
      </button>
    </li>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="mt-1 text-sm text-zinc-200">{children}</dd>
    </div>
  );
}

interface EditFormProps {
  investigation: Investigation;
  onCancel: () => void;
  onSaved: (updated: Investigation) => void;
}

function EditInvestigationForm({ investigation, onCancel, onSaved }: EditFormProps) {
  const [name, setName] = useState(investigation.name);
  const [description, setDescription] = useState(investigation.description ?? "");
  const [status, setStatus] = useState<InvestigationStatus>(investigation.status);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      onSaved(
        await investigationsApi.update(investigation.id, {
          name: name.trim(),
          description: description.trim() || null,
          status,
        }),
      );
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  }

  return (
    <Card title="Edit investigation">
      <form className="space-y-4" onSubmit={handleSubmit}>
        {error && <ErrorState title="Could not save changes" message={error} />}
        <TextField label="Name" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
        <TextAreaField label="Description" maxLength={5000} value={description} onChange={(e) => setDescription(e.target.value)} />
        <SelectField label="Status" value={status} onChange={(e) => setStatus(e.target.value as InvestigationStatus)}>
          {INVESTIGATION_STATUSES.map((value) => (
            <option key={value} value={value}>
              {titleCase(value)}
            </option>
          ))}
        </SelectField>
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onCancel} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" disabled={saving || !name.trim()}>
            {saving ? "Saving..." : "Save"}
          </Button>
        </div>
      </form>
    </Card>
  );
}
