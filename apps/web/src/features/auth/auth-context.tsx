/** Quản lý phiên đăng nhập và cấp trạng thái xác thực cho giao diện. */
"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import type {
  AuthTokenResponse,
  LoginRequest,
  RegisterMemberRequest,
  RegisterOrganizationRequest,
  RegisterRequest,
  User,
} from "@ai-meeting/contracts";
import { createConfiguredApiClient, setAuthToken, ApiError } from "../../lib/api-client";

/** Định nghĩa dữ liệu auth context type truyền giữa các thành phần. */
interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  error: string | null;
  login: (credentials: LoginRequest) => Promise<User>;
  register: (payload: RegisterRequest) => Promise<User>;
  registerOrganization: (payload: RegisterOrganizationRequest) => Promise<User>;
  registerMember: (payload: RegisterMemberRequest) => Promise<User>;
  refreshUser: () => Promise<User | null>;
  logout: () => void;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const TOKEN_KEY = "ai_meeting_auth_token";
const USER_KEY = "ai_meeting_auth_user";

/** Lưu phiên người dùng và cung cấp thao tác đăng nhập, đăng ký doanh nghiệp/thành viên. */
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const clearError = useCallback(() => setError(null), []);

  const persistSession = useCallback((response: AuthTokenResponse): User => {
    setToken(response.accessToken);
    setAuthToken(response.accessToken);
    setUser(response.user);
    localStorage.setItem(TOKEN_KEY, response.accessToken);
    localStorage.setItem(USER_KEY, JSON.stringify(response.user));
    return response.user;
  }, []);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    setAuthToken(null);
    setError(null);
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }, []);

  // Initialize session from localStorage on mount
  useEffect(() => {
    try {
      const storedToken = localStorage.getItem(TOKEN_KEY);
      const storedUser = localStorage.getItem(USER_KEY);
      if (storedToken && storedUser) {
        setToken(storedToken);
        setAuthToken(storedToken);
        setUser(JSON.parse(storedUser));
      }
    } catch {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    } finally {
      setIsLoading(false);
    }
  }, []);

  const refreshUser = useCallback(async (): Promise<User | null> => {
    if (!token) return null;
    try {
      const client = createConfiguredApiClient();
      const verifiedUser = await client.getMe();
      setUser(verifiedUser);
      localStorage.setItem(USER_KEY, JSON.stringify(verifiedUser));
      return verifiedUser;
    } catch (err) {
      if (
        err instanceof ApiError &&
        (err.status === 401 || (err.status === 403 && err.code === "ACCOUNT_REMOVED"))
      ) {
        logout();
      }
      return null;
    }
  }, [token, logout]);

  // Verify session with server if token is present
  useEffect(() => {
    if (!token) return;
    void refreshUser();
  }, [token, refreshUser]);

  /** Gửi thông tin đăng nhập và lưu phiên người dùng. */
  const login = async (credentials: LoginRequest): Promise<User> => {
    setError(null);
    setIsLoading(true);
    try {
      const client = createConfiguredApiClient();
      const response = await client.login(credentials);
      return persistSession(response);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Đăng nhập không thành công. Vui lòng thử lại.";
      setError(message);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  /** Tạo tài khoản cơ bản và lưu phiên người dùng. */
  const register = async (payload: RegisterRequest): Promise<User> => {
    setError(null);
    setIsLoading(true);
    try {
      const client = createConfiguredApiClient();
      const response = await client.register(payload);
      return persistSession(response);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Đăng ký không thành công. Vui lòng thử lại.";
      setError(message);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  /** Đăng ký Doanh nghiệp hoặc Teamwork tự do mới kèm tài khoản quản trị nội bộ. */
  const registerOrganization = async (payload: RegisterOrganizationRequest): Promise<User> => {
    setError(null);
    setIsLoading(true);
    try {
      const client = createConfiguredApiClient();
      const response = await client.registerOrganization(payload);
      return persistSession(response);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Không thể đăng ký tổ chức. Vui lòng thử lại.";
      setError(message);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  /** Nhân viên/thành viên tự tạo tài khoản và tham gia tổ chức bằng mã doanh nghiệp. */
  const registerMember = async (payload: RegisterMemberRequest): Promise<User> => {
    setError(null);
    setIsLoading(true);
    try {
      const client = createConfiguredApiClient();
      const response = await client.registerMember(payload);
      return persistSession(response);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Không thể tham gia tổ chức. Vui lòng thử lại.";
      setError(message);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isLoading,
        isAuthenticated: !!token && !!user,
        error,
        login,
        register,
        registerOrganization,
        registerMember,
        refreshUser,
        logout,
        clearError,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

/** Trả về auth context và báo lỗi khi dùng ngoài AuthProvider. */
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
