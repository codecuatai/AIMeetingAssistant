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

export function createApiClient(baseUrl: string) {
  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        "X-Contract-Version": "1.0.0",
        ...init?.headers,
      },
    });

    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as { error?: { code?: string; message?: string } } | null;
      throw new ApiError(body?.error?.message ?? "API request failed", response.status, body?.error?.code);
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

  return {
    request,
    listMeetings: () => request<{ items: ApiMeeting[] }>("/v1/meetings"),
    getMeeting: (meetingId: string) => request<ApiMeeting>(`/v1/meetings/${meetingId}`),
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
    listAssets: (meetingId: string) => request<ApiAsset[]>(`/v1/meetings/${meetingId}/assets`),
    dispatchPipeline: (meetingId: string) =>
      request<{ meetingId: string; revision: number; status: string; taskId: string }>(
        `/v1/meetings/${meetingId}/pipeline`,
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
  };
}

export function createConfiguredApiClient() {
  return createApiClient(process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api");
}
