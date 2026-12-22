// Client-side checks for the sign-up and password-reset forms. Mirrors backend/app/schemas/auth.py;
// the server re-checks everything.
export const USERNAME_PATTERN = /^[A-Za-z0-9._-]{3,30}$/;
export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const CODE_PATTERN = /^\d{6}$/;

export function passwordProblem(password: string, confirm: string): string | null {
  if (password.length < 8) return "Password must be at least 8 characters.";
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) return "Password must include a letter and a digit.";
  if (password !== confirm) return "Passwords do not match.";
  return null;
}
