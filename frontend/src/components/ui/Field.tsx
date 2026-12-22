import { Eye, EyeOff } from "lucide-react";
import { type InputHTMLAttributes, type SelectHTMLAttributes, type TextareaHTMLAttributes, useId, useState } from "react";

import { cn } from "../../utils/cn";

const controlClasses =
  "w-full rounded-lg border border-line bg-panel px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 " +
  "transition-colors focus:border-zinc-500 focus:ring-2 focus:ring-zinc-500/20 focus:outline-none disabled:opacity-50";

interface FieldProps {
  label: string;
  hint?: string;
}

interface TextFieldProps extends FieldProps, InputHTMLAttributes<HTMLInputElement> {
  /** Keep the browser from filling in saved logins: the field stays read-only until it is focused
   * (browsers never autofill read-only fields; a plain autocomplete="off" is ignored for passwords). */
  noAutofill?: boolean;
}

function FieldShell({ id, label, hint, children }: FieldProps & { id: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-xs font-medium text-zinc-300">
        {label}
      </label>
      {children}
      {hint && <p className="text-xs text-zinc-500">{hint}</p>}
    </div>
  );
}

/** A text input; `type="password"` adds an eye button to show or hide what was typed. */
export function TextField({ label, hint, className, type, noAutofill = false, ...props }: TextFieldProps) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const [locked, setLocked] = useState(noAutofill);
  const isPassword = type === "password";
  const input = (
    <input
      id={id}
      type={isPassword && visible ? "text" : type}
      className={cn(controlClasses, "h-10", isPassword && "pr-10", className)}
      {...props}
      {...(noAutofill && {
        autoComplete: "off",
        readOnly: locked || props.readOnly,
        onFocus: (event: React.FocusEvent<HTMLInputElement>) => {
          setLocked(false);
          props.onFocus?.(event);
        },
      })}
    />
  );
  return (
    <FieldShell id={id} label={label} hint={hint}>
      {isPassword ? (
        <div className="relative">
          {input}
          <button
            type="button"
            onClick={() => setVisible((value) => !value)}
            disabled={props.disabled}
            aria-label={visible ? "Hide password" : "Show password"}
            aria-controls={id}
            title={visible ? "Hide password" : "Show password"}
            className="absolute inset-y-0 right-0 grid w-10 place-items-center rounded-r-lg text-zinc-500 transition-colors hover:text-zinc-200 disabled:opacity-50"
          >
            {visible ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
          </button>
        </div>
      ) : (
        input
      )}
    </FieldShell>
  );
}

export function TextAreaField({
  label,
  hint,
  className,
  ...props
}: FieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId();
  return (
    <FieldShell id={id} label={label} hint={hint}>
      <textarea id={id} rows={4} className={cn(controlClasses, "resize-y", className)} {...props} />
    </FieldShell>
  );
}

export function SelectField({ label, hint, className, ...props }: FieldProps & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId();
  return (
    <FieldShell id={id} label={label} hint={hint}>
      <select id={id} className={cn(controlClasses, "h-10", className)} {...props} />
    </FieldShell>
  );
}
