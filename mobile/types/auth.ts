// Mirrors backend/app/schemas/auth.py and user.py (kept identical to frontend/src/types).

export interface UserRegister {
  first_name: string;
  last_name: string;
  email: string;
  username: string;
  password: string;
  /** From POST /auth/register/verify-code. */
  verification_token: string;
}

export interface CodeSent {
  detail: string;
  expires_in: number;
  resend_after: number;
}

export interface EmailVerified {
  verification_token: string;
  expires_in: number;
}

export interface UserUpdate {
  first_name?: string;
  last_name?: string;
  username?: string;
}

export interface PasswordReset {
  email: string;
  /** From POST /auth/password/verify-code. */
  reset_token: string;
  new_password: string;
}

export interface UserLogin {
  /** The account's email or username. */
  identifier: string;
  password: string;
}

export interface Token {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface User {
  id: number;
  email: string;
  /** "First Last" for new accounts. */
  display_name: string | null;
  /** Null only on accounts created before the two-step sign-up. */
  first_name: string | null;
  last_name: string | null;
  username: string | null;
  is_active: boolean;
  created_at: string;
}
