/** Quản lý phiên đăng nhập và cấp trạng thái xác thực cho giao diện. */
"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import type { User, LoginRequest, RegisterRequest } from "@ai-meeting/contracts";
import { createConfiguredApiClient, setAuthToken, ApiError } from "../../lib/api-client";

/** Định nghĩa dữ liệu auth context type truyền giữa các thành phần. */
interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  error: string | null;
  login: (credentials: LoginRequest) => Promise<void>;
  register: (payload: RegisterRequest) => Promise<void>;
  logout: () => void;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const TOKEN_KEY = "ai_meeting_auth_token";
const USER_KEY = "ai_meeting_auth_user";

/** Lưu phiên người dùng và cung cấp thao tác đăng nhập, đăng ký. */
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const clearError = useCallback(() => setError(null), []);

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
      // Storage access or parse error fallback
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Verify session with server if token is present
  useEffect(() => {
    if (!token) return;
    const client = createConfiguredApiClient();
    client
      .getMe()
      .then((verifiedUser) => {
        setUser(verifiedUser);
        localStorage.setItem(USER_KEY, JSON.stringify(verifiedUser));
      })
      .catch((err) => {
        // If token expired or invalid (401), clear state
        if (err instanceof ApiError && err.status === 401) {
          logout();
        }
      });
  }, [token, logout]);

  /** Gửi thông tin đăng nhập và lưu phiên người dùng. */
  const login = async (credentials: LoginRequest) => {
    setError(null);
    setIsLoading(true);
    try {
      const client = createConfiguredApiClient();
      const response = await client.login(credentials);
      setToken(response.accessToken);
      setAuthToken(response.accessToken);
      setUser(response.user);
      localStorage.setItem(TOKEN_KEY, response.accessToken);
      localStorage.setItem(USER_KEY, JSON.stringify(response.user));
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Đăng nhập không thành công. Vui lòng thử lại.";
      setError(message);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  /** Tạo tài khoản và lưu phiên người dùng. */
  const register = async (payload: RegisterRequest) => {
    setError(null);
    setIsLoading(true);
    try {
      const client = createConfiguredApiClient();
      const response = await client.register(payload);
      setToken(response.accessToken);
      setAuthToken(response.accessToken);
      setUser(response.user);
      localStorage.setItem(TOKEN_KEY, response.accessToken);
      localStorage.setItem(USER_KEY, JSON.stringify(response.user));
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Đăng ký không thành công. Vui lòng thử lại.";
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
