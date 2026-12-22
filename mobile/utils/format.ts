/** API timestamps are UTC ISO strings; show them in the device's local time. */
export function formatDateTime(iso: string | null): string {
  const date = iso ? new Date(iso) : null;
  if (!date || Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

const UNITS: [string, number][] = [
  ["day", 86400],
  ["hour", 3600],
  ["minute", 60],
];

/** "2 minutes ago", "yesterday"; the full date after a week (same rules as the web). */
export function formatRelative(iso: string, now: number = Date.now()): string {
  const time = new Date(iso).getTime();
  if (Number.isNaN(time)) return "—";
  const seconds = Math.round((now - time) / 1000);
  if (Math.abs(seconds) < 45) return "just now";
  if (Math.abs(seconds) >= 7 * 86400) return formatDateTime(iso);
  const [unit, size] = UNITS.find(([, length]) => Math.abs(seconds) >= length) ?? ["minute", 60];
  const count = Math.max(1, Math.round(Math.abs(seconds) / size));
  if (unit === "day" && count === 1) return seconds > 0 ? "yesterday" : "tomorrow";
  const label = `${count} ${unit}${count === 1 ? "" : "s"}`;
  // ponytail: English only (Hermes lacks Intl.RelativeTimeFormat on some builds); localize with the app.
  return seconds > 0 ? `${label} ago` : `in ${label}`;
}

/** "ACTIVE" -> "Active", for showing API enum values. */
export function titleCase(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1).toLowerCase();
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
