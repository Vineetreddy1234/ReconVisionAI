// Same rules and wording as the web (frontend/src/utils/authForm.ts); the server re-checks everything.
export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const CODE_PATTERN = /^\d{6}$/;

export function passwordProblem(password: string, confirm: string): string | null {
  if (password.length < 8) return "Password must be at least 8 characters.";
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) return "Password must include a letter and a digit.";
  if (password !== confirm) return "Passwords do not match.";
  return null;
}
