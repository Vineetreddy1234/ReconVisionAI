import { KeyRound, Mail, Pencil, Trash2, TriangleAlert, UserRound } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";

import { Avatar } from "../components/ProfileMenu";
import ResendLink from "../components/ResendLink";
import UsernameStatus from "../components/UsernameStatus";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import ErrorState from "../components/ui/ErrorState";
import { TextField } from "../components/ui/Field";
import Notice from "../components/ui/Notice";
import PageHeader from "../components/ui/PageHeader";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useCountdown } from "../hooks/useCountdown";
import { useUsernameCheck } from "../hooks/useUsernameCheck";
import { authApi } from "../services/auth";
import { CODE_PATTERN, EMAIL_PATTERN, passwordProblem, USERNAME_PATTERN } from "../utils/authForm";
import { errorText, formatDateTime } from "../utils/format";

export default function ProfilePage() {
  const user = useCurrentUser();
  const name = user.display_name || user.email;

  return (
    <div className="space-y-6">
      <PageHeader title="Profile" subtitle="Manage your ReconVision AI account" />

      <Card>
        <div className="flex items-center gap-4">
          <Avatar name={name} large />
          <div className="min-w-0">
            <p className="truncate text-lg font-semibold text-zinc-50">{name}</p>
            <p className="truncate text-sm text-zinc-400">{user.username ? `@${user.username}` : user.email}</p>
          </div>
        </div>
      </Card>

      <AccountDetails />
      <ChangeEmail />
      <ChangePassword />
      <DeleteAccount />
    </div>
  );
}

function AccountDetails() {
  const { setUser } = useAuth();
  const user = useCurrentUser();
  const [editing, setEditing] = useState(false);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const usernameCheck = useUsernameCheck(editing ? username : "", user.username);

  function startEditing() {
    // Accounts made before names existed have only a display name: start from it ("Daman Singh").
    const [fromDisplayFirst = "", ...fromDisplayRest] = (user.display_name ?? "").trim().split(/\s+/);
    setFirstName(user.first_name ?? fromDisplayFirst);
    setLastName(user.last_name ?? fromDisplayRest.join(" "));
    setUsername(user.username ?? "");
    setError(null);
    setSaved(false);
    setEditing(true);
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!firstName.trim() || !lastName.trim()) return setError("First and last name are required.");
    if (!USERNAME_PATTERN.test(username.trim())) {
      return setError("Username must be 3-30 characters: letters, digits, '.', '_' or '-'.");
    }
    setSaving(true);
    setError(null);
    try {
      setUser(await authApi.updateMe({ first_name: firstName.trim(), last_name: lastName.trim(), username: username.trim() }));
      setEditing(false);
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card
      title="Account details"
      icon={<UserRound className="size-4" aria-hidden />}
      actions={
        !editing && (
          <Button variant="secondary" className="h-8 px-3" onClick={startEditing}>
            <Pencil className="size-3.5" aria-hidden />
            Edit
          </Button>
        )
      }
    >
      {editing ? (
        <form className="space-y-4" onSubmit={handleSave} noValidate>
          {error && <ErrorState title="Could not save your details" message={error} />}
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="First name" autoComplete="given-name" required maxLength={60} autoFocus value={firstName} onChange={(e) => setFirstName(e.target.value)} />
            <TextField label="Last name" autoComplete="family-name" required maxLength={60} value={lastName} onChange={(e) => setLastName(e.target.value)} />
            <div className="space-y-3">
              <TextField
                label="Username"
                autoComplete="off"
                required
                maxLength={30}
                hint="3-30 characters: letters, digits, '.', '_' or '-'."
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
              <UsernameStatus status={usernameCheck} />
            </div>
            <TextField label="Email" value={user.email} disabled hint="Use Change email below to update it." />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setEditing(false)} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving || usernameCheck === "taken" || usernameCheck === "checking"}>
              {saving ? "Saving..." : "Save changes"}
            </Button>
          </div>
        </form>
      ) : (
        <div className="space-y-4">
          {saved && <Notice tone="success" title="Your details have been updated." />}
          <dl className="grid gap-x-8 gap-y-5 sm:grid-cols-2">
            <Detail label="First name">{user.first_name ?? "—"}</Detail>
            <Detail label="Last name">{user.last_name ?? "—"}</Detail>
            <Detail label="Username">{user.username ? `@${user.username}` : "—"}</Detail>
            <Detail label="Email">{user.email}</Detail>
            <Detail label="Member since">{formatDateTime(user.created_at)}</Detail>
            <Detail label="Status">
              <Badge tone={user.is_active ? "success" : "neutral"}>{user.is_active ? "Active" : "Disabled"}</Badge>
            </Detail>
          </dl>
        </div>
      )}
    </Card>
  );
}

function ChangeEmail() {
  const { setUser } = useAuth();
  const user = useCurrentUser();
  const [step, setStep] = useState<1 | 2>(1);
  const [newEmail, setNewEmail] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const resend = useCountdown();

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const sendCode = () =>
    run(async () => {
      const sent = await authApi.sendEmailChangeCode(newEmail.trim());
      resend.start(sent.resend_after);
      setCode("");
      setStep(2);
    });

  function handleSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!EMAIL_PATTERN.test(newEmail.trim())) return setError("Enter a valid email address.");
    setDone(false);
    void sendCode();
  }

  function handleConfirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!CODE_PATTERN.test(code)) return setError("Enter the 6-digit code from the email.");
    void run(async () => {
      setUser(await authApi.confirmEmailChange(newEmail.trim(), code));
      setStep(1);
      setNewEmail("");
      setDone(true);
    });
  }

  return (
    <Card title="Change email" icon={<Mail className="size-4" aria-hidden />}>
      {step === 1 ? (
        <form className="space-y-4" onSubmit={handleSend} noValidate>
          {error && <ErrorState title="Could not send the code" message={error} />}
          {done && !error && <Notice tone="success" title={`Your email is now ${user.email}.`} />}
          <p className="text-sm text-zinc-400">
            Currently <span className="text-zinc-200">{user.email}</span>. We'll send a 6-digit code to the new address; your
            email only changes once you enter it.
          </p>
          <TextField label="New email" type="email" noAutofill required value={newEmail} onChange={(e) => setNewEmail(e.target.value)} />
          <div className="flex justify-end">
            <Button type="submit" disabled={busy || !newEmail.trim()}>
              {busy ? "Sending code..." : "Send code"}
            </Button>
          </div>
        </form>
      ) : (
        <form className="space-y-4" onSubmit={handleConfirm} noValidate>
          {error ? (
            <ErrorState title="Could not change your email" message={error} />
          ) : (
            <Notice tone="info" title="Check the new inbox">
              We sent a 6-digit code to <span className="text-zinc-200">{newEmail.trim()}</span>. It expires in 10 minutes.
            </Notice>
          )}
          <TextField
            label="Confirmation code"
            inputMode="numeric"
            autoComplete="one-time-code"
            required
            maxLength={6}
            autoFocus
            placeholder="000000"
            className="text-center font-mono text-lg tracking-[0.5em] sm:max-w-xs"
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
          />
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
            <ResendLink seconds={resend.seconds} disabled={busy} onResend={() => void sendCode()} />
            <div className="flex justify-end gap-2">
              <Button
                variant="ghost"
                onClick={() => {
                  setError(null);
                  setStep(1);
                }}
                disabled={busy}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={busy || code.length !== 6}>
                {busy ? "Confirming..." : "Confirm new email"}
              </Button>
            </div>
          </div>
        </form>
      )}
    </Card>
  );
}

function ChangePassword() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const problem = passwordProblem(next, confirm);
    if (problem) return setError(problem);
    setSaving(true);
    setError(null);
    setDone(false);
    try {
      await authApi.changePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      setDone(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card title="Change password" icon={<KeyRound className="size-4" aria-hidden />}>
      <form className="space-y-4" onSubmit={handleSubmit} noValidate>
        {error && <ErrorState title="Could not change your password" message={error} />}
        {done && !error && <Notice tone="success" title="Your password has been changed." />}
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField label="Current password" type="password" noAutofill required maxLength={128} value={current} onChange={(e) => setCurrent(e.target.value)} />
          <TextField label="New password" type="password" autoComplete="new-password" required maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} />
          <TextField label="Confirm new password" type="password" autoComplete="new-password" required maxLength={128} value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </div>
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-zinc-500">At least 8 characters, including a letter and a digit.</p>
          <Button type="submit" disabled={saving || !current || !next || !confirm}>
            {saving ? "Changing..." : "Change password"}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function DeleteAccount() {
  const { logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function handleDelete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setDeleting(true);
    setError(null);
    try {
      await authApi.deleteMe(password);
      logout(); // the account is gone: back to the sign-in page
    } catch (err) {
      setError(errorText(err));
      setDeleting(false);
    }
  }

  return (
    <Card title="Delete account" icon={<Trash2 className="size-4 text-red-300" aria-hidden />} className="border-red-400/20">
      {!open ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-zinc-400">
            Permanently delete your account and everything in it. This cannot be undone.
          </p>
          <Button variant="secondary" className="shrink-0 text-red-300 hover:border-red-400/40 hover:text-red-200" onClick={() => setOpen(true)}>
            <Trash2 className="size-4" aria-hidden />
            Delete account
          </Button>
        </div>
      ) : (
        <form className="space-y-4" onSubmit={handleDelete} noValidate>
          <div className="flex items-start gap-3 rounded-lg border border-red-400/20 bg-red-400/5 p-3.5" role="alert">
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-red-300" aria-hidden />
            <div className="text-sm">
              <p className="font-medium text-red-200">This permanently deletes your account.</p>
              <p className="mt-0.5 text-xs text-zinc-400">
                All of your investigations, usernames, OSINT results, uploaded images and face data are deleted with it.
                This cannot be undone.
              </p>
            </div>
          </div>
          {error && <ErrorState title="Could not delete your account" message={error} />}
          <TextField
            label="Enter your password to confirm"
            type="password"
            noAutofill
            required
            maxLength={128}
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              onClick={() => {
                setOpen(false);
                setPassword("");
                setError(null);
              }}
              disabled={deleting}
            >
              Cancel
            </Button>
            <Button type="submit" className="bg-none! bg-red-500! text-white! shadow-none! hover:bg-red-400!" disabled={deleting || !password}>
              <Trash2 className="size-4" aria-hidden />
              {deleting ? "Deleting..." : "Delete my account"}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="mt-1 truncate text-sm text-zinc-100">{children}</dd>
    </div>
  );
}
