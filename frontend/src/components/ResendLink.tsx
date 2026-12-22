/** "Resend code", disabled with a countdown until the server allows another code. */
export default function ResendLink({ seconds, disabled, onResend }: { seconds: number; disabled: boolean; onResend: () => void }) {
  return (
    <p className="text-center text-xs text-zinc-500">
      Didn't get it?{" "}
      {seconds > 0 ? (
        <span>Resend in {seconds}s</span>
      ) : (
        <button
          type="button"
          onClick={onResend}
          disabled={disabled}
          className="font-medium text-zinc-200 underline-offset-4 hover:underline disabled:opacity-50"
        >
          Resend code
        </button>
      )}
    </p>
  );
}
