import type { CodeSent, EmailVerified, PasswordReset, Token, User, UserLogin, UserRegister, UserUpdate } from "../types/auth";
import { API_PREFIX, request } from "./api";

export const authApi = {
  register: (data: UserRegister) => request<User>(`${API_PREFIX}/auth/register`, { method: "POST", body: data, auth: false }),
  login: (data: UserLogin) => request<Token>(`${API_PREFIX}/auth/login`, { method: "POST", body: data, auth: false }),
  me: () => request<User>(`${API_PREFIX}/auth/me`),
  usernameAvailable: (username: string) =>
    request<{ username: string; available: boolean }>(
      `${API_PREFIX}/auth/username-available?${new URLSearchParams({ username })}`,
      { auth: false },
    ),
  updateMe: (data: UserUpdate) => request<User>(`${API_PREFIX}/auth/me`, { method: "PATCH", body: data }),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<{ detail: string }>(`${API_PREFIX}/auth/me/password`, {
      method: "POST",
      body: { current_password: currentPassword, new_password: newPassword },
    }),
  sendEmailChangeCode: (newEmail: string) =>
    request<CodeSent>(`${API_PREFIX}/auth/me/email/send-code`, { method: "POST", body: { new_email: newEmail } }),
  confirmEmailChange: (newEmail: string, code: string) =>
    request<User>(`${API_PREFIX}/auth/me/email`, { method: "POST", body: { new_email: newEmail, code } }),
  deleteMe: (password: string) => request<void>(`${API_PREFIX}/auth/me`, { method: "DELETE", body: { password } }),
  /** `firstName` only personalises the greeting in the email. */
  sendSignupCode: (email: string, firstName?: string) =>
    request<CodeSent>(`${API_PREFIX}/auth/register/send-code`, {
      method: "POST",
      body: { email, first_name: firstName || undefined },
      auth: false,
    }),
  verifySignupCode: (email: string, code: string) =>
    request<EmailVerified>(`${API_PREFIX}/auth/register/verify-code`, { method: "POST", body: { email, code }, auth: false }),
  forgotPassword: (email: string) =>
    request<CodeSent>(`${API_PREFIX}/auth/password/forgot`, { method: "POST", body: { email }, auth: false }),
  verifyResetCode: (email: string, code: string) =>
    request<EmailVerified>(`${API_PREFIX}/auth/password/verify-code`, { method: "POST", body: { email, code }, auth: false }),
  resetPassword: (data: PasswordReset) =>
    request<{ detail: string }>(`${API_PREFIX}/auth/password/reset`, { method: "POST", body: data, auth: false }),
};
