export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface ApiMeeting {
  meetingId: string;
  title: string;
  anchorDatetime: string;
  operationalMode: "REALTIME_STREAMING" | "HYBRID_AUDIT";
  status: string;
  pipelineRevision: number;
}

export interface ApiUtterance {
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  text: string;
}

export interface ApiAsset {
  assetId: string;
  meetingId: string;
  kind: string;
  objectKey: string;
  contentType: string;
  byteSize: number;
  sha256: string;
  downloadUrl?: string | null;
}

export interface ApiPipelineStage {
  stage: string;
  status: "RUNNING" | "COMPLETED" | "FAILED";
  error?: string | null;
}

export interface ApiChatResponse {
  answer: string;
  citations: Array<{
    sourceIds: string[];
    quote: string;
    startTime: number;
    endTime: number;
    score: number;
  }>;
}

import type { AuthTokenResponse, LoginRequest, RegisterRequest, User } from "@ai-meeting/contracts";

let currentAuthToken: string | null = null;

export function setAuthToken(token: string | null) {
  currentAuthToken = token;
}

export function getAuthToken(): string | null {
  if (currentAuthToken) return currentAuthToken;
  if (typeof window !== "undefined") {
    try {
      return localStorage.getItem("ai_meeting_auth_token");
    } catch {
      return null;
    }
  }
  return null;
}

export function createApiClient(baseUrl: string) {
  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const token = getAuthToken();
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      "X-Contract-Version": "1.0.0",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...((init?.headers as Record<string, string>) ?? {}),
    };

    const response = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as {
        error?: { code?: string; message?: string };
        detail?: { code?: string; message?: string } | Array<{ msg?: string }> | string;
      } | null;

      let message = "Yêu cầu máy chủ thất bại.";
      let code: string | undefined;

      if (body?.error?.message) {
        message = body.error.message;
        code = body.error.code;
      } else if (body?.detail) {
        if (typeof body.detail === "string") {
          message = body.detail;
        } else if (Array.isArray(body.detail)) {
          message = body.detail.map((item) => item.msg ?? "Dữ liệu không hợp lệ").join(", ");
        } else if (typeof body.detail === "object") {
          message = body.detail.message ?? "Lỗi xác thực dữ liệu";
          code = body.detail.code;
        }
      }
      throw new ApiError(message, response.status, code);
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  async function uploadAsset(meetingId: string, file: File): Promise<ApiAsset> {
    return request<ApiAsset>(`/v1/meetings/${meetingId}/assets`, {
      method: "POST",
      body: file,
      headers: {
        "Content-Type": file.type || "application/octet-stream",
        "X-Filename": file.name,
      },
    });
  }

  async function downloadExport(meetingId: string, exportId: string): Promise<Blob> {
    const token = getAuthToken();
    const response = await fetch(`${baseUrl}/v1/meetings/${meetingId}/exports/${exportId}/download`, {
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        "X-Contract-Version": "1.0.0",
      },
    });
    if (!response.ok) throw new ApiError("Không thể tải biên bản xuống máy.", response.status);
    return response.blob();
  }

  return {
    request,
    listMeetings: () => request<{ items: ApiMeeting[] }>("/v1/meetings"),
    getMeeting: (meetingId: string) => request<ApiMeeting>(`/v1/meetings/${meetingId}`),
    listPipelineStages: (meetingId: string) => request<ApiPipelineStage[]>(`/v1/meetings/${meetingId}/pipeline/stages`),
    deleteMeeting: (meetingId: string) =>
      request<void>(`/v1/meetings/${meetingId}`, { method: "DELETE" }),
    createMeeting: (payload: {
      title: string;
      anchorDatetime: string;
      operationalMode: "REALTIME_STREAMING" | "HYBRID_AUDIT";
    }) => request<ApiMeeting>("/v1/meetings", { method: "POST", body: JSON.stringify(payload) }),
    startRecording: (meetingId: string) =>
      request<ApiMeeting>(`/v1/meetings/${meetingId}/recording/start`, { method: "POST" }),
    uploadAsset,
    downloadExport,
    listAssets: (meetingId: string) => request<ApiAsset[]>(`/v1/meetings/${meetingId}/assets`),
    dispatchPipeline: (meetingId: string) =>
      request<{ meetingId: string; revision: number; status: string; taskId: string }>(
        `/v1/meetings/${meetingId}/pipeline`,
        { method: "POST" },
      ),
    retrySummary: (meetingId: string) =>
      request<{ meetingId: string; revision: number; status: string; taskId: string }>(
        `/v1/meetings/${meetingId}/summary/retry`,
        { method: "POST" },
      ),
    getTranscript: (meetingId: string) =>
      request<{ meetingId: string; utterances: ApiUtterance[] }>(`/v1/meetings/${meetingId}/transcript`),
    getSummary: (meetingId: string) => request<Record<string, unknown>>(`/v1/meetings/${meetingId}/summary`),
    updateAction: (meetingId: string, taskId: string, payload: { status?: string; assignee?: string }) =>
      request<Record<string, unknown>>(`/v1/meetings/${meetingId}/actions/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    createAction: (meetingId: string, payload: {
      taskDescription: string;
      assignee?: string | null;
      priority: "HIGH" | "MEDIUM" | "LOW";
      category: string;
      deadlineIso?: string | null;
    }) => request<Record<string, unknown>>(`/v1/meetings/${meetingId}/actions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
    review: (meetingId: string, decision: "CONFIRM" | "REJECT") =>
      request<ApiMeeting>(`/v1/meetings/${meetingId}/review`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      }),
    chat: (meetingId: string, question: string, limit = 6) =>
      request<ApiChatResponse>(`/v1/meetings/${meetingId}/chat`, {
        method: "POST",
        body: JSON.stringify({ question, limit }),
      }),
    exportMeeting: (meetingId: string, format: "markdown" | "json") =>
      request<{ asset: ApiAsset }>(`/v1/meetings/${meetingId}/export`, {
        method: "POST",
        body: JSON.stringify({ format }),
      }),
    login: (payload: LoginRequest) =>
      request<AuthTokenResponse>("/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    register: (payload: RegisterRequest) =>
      request<AuthTokenResponse>("/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    getMe: () => request<User>("/v1/auth/me"),
  };
}

export function createConfiguredApiClient() {
  return createApiClient(process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api");
}
