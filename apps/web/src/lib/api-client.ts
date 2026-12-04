/** Gọi API backend, xử lý lỗi và đính kèm token xác thực. */
/** Mang trạng thái HTTP và nội dung lỗi từ backend. */
export class ApiError extends Error {
  /** Giữ mã HTTP và mã lỗi ứng dụng để giao diện xử lý theo ngữ cảnh. */
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Backend công bố khả năng thực tế; không chứa credential hoặc endpoint riêng. */
export interface ApiAiCapabilities {
  aiMode: "local" | "api_key" | "auto";
  speakerAutoMerge?: boolean;
  diarization: { canRetry: boolean; supportsSpeakerBounds: boolean };
  realtime?: { available: boolean; protocolVersion: number; supportsPartials: boolean; frameMs: number };
}

export interface ApiTranscriptPreview {
  text?: string;
  segments?: Array<{
    sourceId: string;
    startTime: number;
    endTime: number;
    text: string;
    speakerLabel: string;
    speakerDisplayName?: string | null;
    speakerUserId?: string | null;
    identitySource?: string | null;
    matchScore?: number | null;
    isFinal?: boolean;
    isSpeakerProvisional?: boolean;
    speakerRevision?: number;
    segmentRevision?: number;
    timestampSource?: "provider" | "capture_approximate";
  }>;
  isFinal?: boolean;
  liveSpeakerDiarized?: boolean;
  processingStatus?: "IDLE" | "RUNNING" | "FINALIZING" | "FAILED";
  revision: number;
  status: string;
  source?: "batch" | "recording";
  protocolVersion?: number;
  sessionId?: string;
  cursor?: number;
  coverageComplete?: boolean;
  sequence?: number;
  sampleCount?: number;
  endSeconds?: number;
}

/** Định nghĩa dữ liệu api meeting truyền giữa các thành phần. */
export interface ApiMeeting {
  meetingId: string;
  title: string;
  anchorDatetime: string;
  operationalMode: "REALTIME_STREAMING" | "HYBRID_AUDIT";
  status: string;
  pipelineRevision: number;
  organizationId?: string;
  projectId?: string | null;
  departmentId?: string | null;
  visibility?: MeetingVisibility;
  createdBy?: string;
}

/** Định nghĩa dữ liệu api utterance truyền giữa các thành phần. */
export interface ApiUtterance {
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  text: string;
  speakerDisplayName?: string | null;
  speakerUserId?: string | null;
  identitySource?: string | null;
  matchScore?: number | null;
}

/** Định nghĩa dữ liệu api asset truyền giữa các thành phần. */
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

/** Định nghĩa dữ liệu api pipeline stage truyền giữa các thành phần. */
export interface ApiPipelineStage {
  stage: string;
  status: "RUNNING" | "COMPLETED" | "FAILED";
  error?: string | null;
}

/** Định nghĩa dữ liệu api chat response truyền giữa các thành phần. */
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

import type {
  AdminCreateMemberRequest,
  AdminCreateMemberResponse,
  AdminResetPasswordRequest,
  AdminResetPasswordResponse,
  AuthTokenResponse,
  ChangePasswordRequest,
  ChangePasswordResponse,
  ChatChannel,
  ChatChannelMember,
  ChatMessage,
  ChatMessagesPage,
  DepartmentAdmin,
  LoginRequest,
  MeetingVisibility,
  MembershipStatus,
  OrganizationDetail,
  OrganizationLookupResponse,
  OrganizationMember,
  OrgVoiceProfile,
  AssignableOrgMember,
  ProjectActionRollupItem,
  ProjectChatResponse,
  ProjectDecisionRollupItem,
  ProjectDetail,
  ProjectMember,
  ProjectRole,
  ProjectStatus,
  ProjectSummary,
  RegisterMemberRequest,
  RegisterOrganizationRequest,
  RegisterRequest,
  SpeakerIdentity,
  User,
  UserRole,
  VoiceProfileResponse,
} from "@ai-meeting/contracts";

let currentAuthToken: string | null = null;

/** Lưu token để các yêu cầu API tiếp theo dùng xác thực. */
export function setAuthToken(token: string | null) {
  currentAuthToken = token;
}

/** Đọc token xác thực đang lưu ở client. */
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

/** Tạo nhóm phương thức gọi backend với URL gốc và token. */
export function createApiClient(baseUrl: string) {
  /** Gửi HTTP request, xử lý JSON và chuyển lỗi HTTP thành ApiError. */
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

  /** Tải media cuộc họp lên backend. */
  async function uploadAsset(meetingId: string, file: File): Promise<ApiAsset> {
    return request<ApiAsset>(`/v1/meetings/${meetingId}/assets`, {
      method: "POST",
      body: file,
      headers: {
        "Content-Type": file.type || "application/octet-stream",
        "X-Filename": `UTF-8''${encodeURIComponent(file.name)}`,
      },
    });
  }

  /** Tải tệp biên bản đã xuất về trình duyệt. */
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
    getAiCapabilities: () => request<ApiAiCapabilities>("/v1/system/ai-capabilities"),
    listMeetings: () => request<{ items: ApiMeeting[] }>("/v1/meetings"),
    getMeeting: (meetingId: string) => request<ApiMeeting>(`/v1/meetings/${meetingId}`),
    listPipelineStages: (meetingId: string) => request<ApiPipelineStage[]>(`/v1/meetings/${meetingId}/pipeline/stages`),
    deleteMeeting: (meetingId: string) =>
      request<void>(`/v1/meetings/${meetingId}`, { method: "DELETE" }),
    createMeeting: (payload: {
      title: string;
      anchorDatetime: string;
      operationalMode: "REALTIME_STREAMING" | "HYBRID_AUDIT";
      projectId?: string | null;
      departmentId?: string | null;
      visibility?: MeetingVisibility;
    }) => request<ApiMeeting>("/v1/meetings", { method: "POST", body: JSON.stringify(payload) }),
    updateMeeting: (meetingId: string, payload: { title?: string; projectId?: string | null }) =>
      request<ApiMeeting>(`/v1/meetings/${meetingId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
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
    retryDiarization: (meetingId: string, minSpeakers?: number, maxSpeakers?: number) =>
      request<{ meetingId: string; revision: number; status: string; taskId: string }>(
        `/v1/meetings/${meetingId}/diarization/retry`,
        { method: "POST", body: JSON.stringify({ minSpeakers, maxSpeakers }) },
      ),
    getTranscript: (meetingId: string) =>
      request<{ meetingId: string; utterances: ApiUtterance[] }>(`/v1/meetings/${meetingId}/transcript`),
    getTranscriptPreview: (meetingId: string) => request<ApiTranscriptPreview>(`/v1/meetings/${meetingId}/transcript/preview`),
    mergeSpeakers: (meetingId: string, sourceSpeaker: string, targetSpeaker: string) =>
      request<{ updatedUtterances: number }>(`/v1/meetings/${meetingId}/speakers/merge`, {
        method: "POST", body: JSON.stringify({ sourceSpeaker, targetSpeaker }),
      }),
    correctUtteranceSpeaker: (meetingId: string, sourceId: string, speakerLabel: string) =>
      request<{ sourceId: string; speakerLabel: string }>(`/v1/meetings/${meetingId}/transcript/speaker`, {
        method: "PATCH", body: JSON.stringify({ sourceId, speakerLabel }),
      }),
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
    createDecision: (meetingId: string, payload: {
      title: string;
      status: "FINAL" | "TENTATIVE" | "UNRESOLVED";
      rationale?: string | null;
    }) => request<Record<string, unknown>>(`/v1/meetings/${meetingId}/decisions`, {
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
    registerOrganization: (payload: RegisterOrganizationRequest) =>
      request<AuthTokenResponse>("/v1/auth/register-organization", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    registerMember: (payload: RegisterMemberRequest) =>
      request<AuthTokenResponse>("/v1/auth/register-member", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    lookupOrganization: (code: string) =>
      request<OrganizationLookupResponse>(
        `/v1/organizations/lookup?code=${encodeURIComponent(code.trim())}`,
      ),
    getMe: () => request<User>("/v1/auth/me"),
    changePassword: (payload: ChangePasswordRequest) =>
      request<ChangePasswordResponse>("/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    getMyVoiceProfile: () => request<VoiceProfileResponse>("/v1/users/me/voice-profile"),
    uploadMyVoiceProfile: (audio: Blob, contentType?: string) =>
      request<VoiceProfileResponse>("/v1/users/me/voice-profile", {
        method: "POST",
        body: audio,
        headers: {
          "Content-Type": contentType || audio.type || "audio/wav",
        },
      }),
    deleteMyVoiceProfile: () =>
      request<void>("/v1/users/me/voice-profile", { method: "DELETE" }),
    getOrganization: () => request<OrganizationDetail>("/v1/org"),
    updateOrganization: (payload: {
      organizationName?: string;
      requireMemberApproval?: boolean;
      requireVoiceEnrollment?: boolean;
    }) =>
      request<OrganizationDetail>("/v1/org", {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    rotateCompanyCode: () =>
      request<OrganizationDetail>("/v1/org/company-code/rotate", { method: "POST" }),
    listDepartments: () => request<DepartmentAdmin[]>("/v1/org/departments"),
    createDepartment: (name: string) =>
      request<DepartmentAdmin>("/v1/org/departments", {
        method: "POST",
        body: JSON.stringify({ name }),
      }),
    updateDepartment: (departmentId: string, name: string) =>
      request<DepartmentAdmin>(`/v1/org/departments/${departmentId}`, {
        method: "PATCH",
        body: JSON.stringify({ name }),
      }),
    deleteDepartment: (departmentId: string, unassignMembers = false) =>
      request<void>(
        `/v1/org/departments/${departmentId}${unassignMembers ? "?unassignMembers=true" : ""}`,
        { method: "DELETE" },
      ),
    listMembers: (filters?: { status?: MembershipStatus; departmentId?: string }) => {
      const params = new URLSearchParams();
      if (filters?.status) params.set("status", filters.status);
      if (filters?.departmentId) params.set("departmentId", filters.departmentId);
      const query = params.toString();
      return request<OrganizationMember[]>(`/v1/org/members${query ? `?${query}` : ""}`);
    },
    createMember: (payload: AdminCreateMemberRequest) =>
      request<AdminCreateMemberResponse>("/v1/org/members", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    resetMemberPassword: (userId: string, payload?: AdminResetPasswordRequest) =>
      request<AdminResetPasswordResponse>(`/v1/org/members/${userId}/reset-password`, {
        method: "POST",
        body: JSON.stringify(payload ?? {}),
      }),
    approveMember: (userId: string) =>
      request<OrganizationMember>(`/v1/org/members/${userId}/approve`, { method: "POST" }),
    updateMember: (
      userId: string,
      payload: { departmentId?: string | null; role?: UserRole },
    ) =>
      request<OrganizationMember>(`/v1/org/members/${userId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    removeMember: (userId: string) =>
      request<{ userId: string; membershipStatus: MembershipStatus }>(`/v1/org/members/${userId}`, {
        method: "DELETE",
      }),
    fetchMemberVoiceSample: async (userId: string): Promise<Blob> => {
      const token = getAuthToken();
      const response = await fetch(`${baseUrl}/v1/org/members/${userId}/voice-sample`, {
        method: "GET",
        cache: "no-store",
        headers: {
          "X-Contract-Version": "1.0.0",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as {
          detail?: { code?: string; message?: string } | string;
        } | null;
        const message =
          typeof body?.detail === "string"
            ? body.detail
            : body?.detail?.message ?? "Không thể tải mẫu giọng nói của nhân viên này.";
        const code = typeof body?.detail === "object" ? body?.detail?.code : undefined;
        throw new ApiError(message, response.status, code);
      }
      return response.blob();
    },
    resetMemberVoiceProfile: (userId: string, reason?: string) =>
      request<OrganizationMember>(`/v1/org/members/${userId}/voice-profile/reset`, {
        method: "POST",
        body: JSON.stringify(reason?.trim() ? { reason: reason.trim() } : {}),
      }),
    listSpeakers: (meetingId: string) =>
      request<SpeakerIdentity[]>(`/v1/meetings/${meetingId}/speakers`),
    assignSpeaker: (
      meetingId: string,
      speakerLabel: string,
      payload: { userId?: string | null; voiceProfileId?: string | null; displayName?: string | null },
    ) =>
      request<SpeakerIdentity>(
        `/v1/meetings/${meetingId}/speakers/${encodeURIComponent(speakerLabel)}/assign`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
    enrollMeetingSpeakerVoice: (
      meetingId: string,
      speakerLabel: string,
      payload: { displayName: string; departmentId?: string | null; note?: string | null },
    ) =>
      request<OrgVoiceProfile>(
        `/v1/meetings/${meetingId}/speakers/${encodeURIComponent(speakerLabel)}/enroll-voice`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
    listVoiceDirectory: () => request<OrgVoiceProfile[]>("/v1/voice-directory"),
    createVoiceDirectoryEntry: async (payload: {
      displayName: string;
      audio: Blob;
      filename?: string;
      departmentId?: string | null;
      note?: string | null;
    }): Promise<OrgVoiceProfile> => {
      const formData = new FormData();
      formData.append("displayName", payload.displayName.trim());
      if (payload.departmentId) formData.append("departmentId", payload.departmentId);
      if (payload.note?.trim()) formData.append("note", payload.note.trim());
      formData.append("file", payload.audio, payload.filename ?? "voice-sample.webm");
      const token = getAuthToken();
      const response = await fetch(`${baseUrl}/v1/voice-directory`, {
        method: "POST",
        body: formData,
        headers: {
          "X-Contract-Version": "1.0.0",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as {
          detail?: { code?: string; message?: string } | string;
        } | null;
        const message =
          typeof body?.detail === "string"
            ? body.detail
            : body?.detail?.message ?? "Không thể lưu mẫu giọng nói vào danh bạ.";
        const code = typeof body?.detail === "object" ? body?.detail?.code : undefined;
        throw new ApiError(message, response.status, code);
      }
      return (await response.json()) as OrgVoiceProfile;
    },
    fetchVoiceDirectorySample: async (profileId: string): Promise<Blob> => {
      const token = getAuthToken();
      const response = await fetch(`${baseUrl}/v1/voice-directory/${profileId}/sample`, {
        method: "GET",
        cache: "no-store",
        headers: {
          "X-Contract-Version": "1.0.0",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!response.ok) {
        throw new ApiError("Không thể phát mẫu giọng nói.", response.status);
      }
      return response.blob();
    },
    updateVoiceDirectoryEntry: (
      profileId: string,
      payload: { displayName?: string; departmentId?: string | null; note?: string | null },
    ) =>
      request<OrgVoiceProfile>(`/v1/voice-directory/${profileId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    deleteVoiceDirectoryEntry: (profileId: string) =>
      request<void>(`/v1/voice-directory/${profileId}`, {
        method: "DELETE",
      }),
    listProjects: () => request<ProjectSummary[]>("/v1/projects"),
    listAssignableProjectMembers: () =>
      request<AssignableOrgMember[]>("/v1/projects/assignable-members"),
    createProject: (payload: {
      name: string;
      code?: string | null;
      description?: string | null;
      managerUserId?: string | null;
      departmentId?: string | null;
    }) =>
      request<ProjectDetail>("/v1/projects", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    getProject: (projectId: string) => request<ProjectDetail>(`/v1/projects/${projectId}`),
    updateProject: (
      projectId: string,
      payload: {
        name?: string;
        code?: string | null;
        description?: string | null;
        status?: ProjectStatus;
        managerUserId?: string | null;
      },
    ) =>
      request<ProjectDetail>(`/v1/projects/${projectId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    deleteProject: (projectId: string) =>
      request<void>(`/v1/projects/${projectId}`, { method: "DELETE" }),
    addProjectMember: (projectId: string, payload: { userId: string; role: ProjectRole }) =>
      request<ProjectMember>(`/v1/projects/${projectId}/members`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    updateProjectMember: (projectId: string, userId: string, role: ProjectRole) =>
      request<ProjectMember>(`/v1/projects/${projectId}/members/${userId}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }),
    removeProjectMember: (projectId: string, userId: string) =>
      request<void>(`/v1/projects/${projectId}/members/${userId}`, { method: "DELETE" }),
    listProjectMeetings: (projectId: string) =>
      request<ApiMeeting[]>(`/v1/projects/${projectId}/meetings`),
    listProjectActions: (
      projectId: string,
      options?: { status?: string; assignee?: string; unassignedOnly?: boolean },
    ) => {
      const params = new URLSearchParams();
      if (options?.status) params.set("status", options.status);
      if (options?.assignee) params.set("assignee", options.assignee);
      if (options?.unassignedOnly) params.set("unassignedOnly", "true");
      const q = params.toString();
      return request<ProjectActionRollupItem[]>(
        `/v1/projects/${projectId}/actions${q ? `?${q}` : ""}`,
      );
    },
    listProjectDecisions: (projectId: string, status?: string) =>
      request<ProjectDecisionRollupItem[]>(
        `/v1/projects/${projectId}/decisions${status ? `?status=${encodeURIComponent(status)}` : ""}`,
      ),
    chatProject: (
      projectId: string,
      question: string,
      chatHistory: Array<{ role: string; content: string }> = [],
    ) =>
      request<ProjectChatResponse>(`/v1/projects/${projectId}/chat`, {
        method: "POST",
        body: JSON.stringify({ question, chatHistory }),
      }),
    listChatChannels: () => request<ChatChannel[]>("/v1/chat/channels"),
    updateChatChannel: (
      channelId: string,
      payload: {
        description?: string | null;
        isAnnouncementOnly?: boolean;
        autoPostMeetingSummary?: boolean;
      },
    ) =>
      request<ChatChannel>(`/v1/chat/channels/${channelId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    listChatChannelMembers: (channelId: string) =>
      request<ChatChannelMember[]>(`/v1/chat/channels/${channelId}/members`),
    listChatMessages: (
      channelId: string,
      options?: { before?: string; after?: string; limit?: number; q?: string },
    ) => {
      const params = new URLSearchParams();
      if (options?.before) params.set("before", options.before);
      if (options?.after) params.set("after", options.after);
      if (options?.limit) params.set("limit", String(options.limit));
      if (options?.q) params.set("q", options.q);
      const query = params.toString();
      return request<ChatMessagesPage>(
        `/v1/chat/channels/${channelId}/messages${query ? `?${query}` : ""}`,
      );
    },
    sendChatMessage: (channelId: string, content: string, replyToMessageId?: string) =>
      request<ChatMessage>(`/v1/chat/channels/${channelId}/messages`, {
        method: "POST",
        body: JSON.stringify({
          content,
          ...(replyToMessageId ? { replyToMessageId } : {}),
        }),
      }),
    deleteChatMessage: (channelId: string, messageId: string) =>
      request<ChatMessage>(`/v1/chat/channels/${channelId}/messages/${messageId}`, {
        method: "DELETE",
      }),
    markChatChannelRead: (channelId: string, lastReadMessageId?: string) =>
      request<{ channelId: string; unreadCount: number }>(`/v1/chat/channels/${channelId}/read`, {
        method: "POST",
        body: JSON.stringify(lastReadMessageId ? { lastReadMessageId } : {}),
      }),
    chatWebSocketUrl: () => {
      const wsBase = baseUrl.replace(/^http:/i, "ws:").replace(/^https:/i, "wss:");
      return `${wsBase}/v1/chat/ws`;
    },
  };
}

/** Tạo API client theo cấu hình môi trường của frontend. */
export function createConfiguredApiClient() {
  return createApiClient(process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api");
}
