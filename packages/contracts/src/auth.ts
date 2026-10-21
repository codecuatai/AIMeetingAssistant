/** Định nghĩa hợp đồng auth dùng chung giữa frontend và backend. */
/** Định nghĩa dữ liệu user role truyền giữa các thành phần. */
export type UserRole = "OWNER" | "ADMIN" | "HOST" | "PARTICIPANT" | "REVIEWER";

/** Định nghĩa dữ liệu user truyền giữa các thành phần. */
export interface User {
  id: string;
  email: string;
  displayName: string;
  role: UserRole;
  organizationId: string;
  organizationName?: string;
}

/** Định nghĩa dữ liệu auth token response truyền giữa các thành phần. */
export interface AuthTokenResponse {
  accessToken: string;
  tokenType: "Bearer";
  expiresIn: number;
  user: User;
}

/** Định nghĩa dữ liệu login request truyền giữa các thành phần. */
export interface LoginRequest {
  email: string;
  password: string;
}

/** Định nghĩa dữ liệu register request truyền giữa các thành phần. */
export interface RegisterRequest {
  email: string;
  password: string;
  displayName: string;
  organizationName?: string;
}
