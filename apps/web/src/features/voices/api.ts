/** API client và tiện ích mã hóa WAV PCM16 cho tính năng thu âm giọng mẫu và danh bạ giọng nói. */

import type {
  VoiceProfileDetail,
  VoiceProfileListResponse,
  VoiceProfileStatus,
} from "@ai-meeting/contracts";
import { ApiError, getAuthToken } from "../../lib/api-client";

const BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";

async function parseError(response: Response): Promise<never> {
  const body = (await response.json().catch(() => null)) as {
    detail?: string | { message?: string } | Array<{ msg?: string }>;
  } | null;
  let message = "Không thể kết nối tới máy chủ xử lý giọng nói.";
  if (typeof body?.detail === "string") {
    message = body.detail;
  } else if (Array.isArray(body?.detail)) {
    message = body.detail.map((item) => item.msg ?? "Dữ liệu không hợp lệ").join(", ");
  } else if (body?.detail && typeof body.detail === "object" && body.detail.message) {
    message = body.detail.message;
  }
  throw new ApiError(message, response.status);
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getAuthToken();
  return {
    "X-Contract-Version": "1.0.0",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...extra,
  };
}

export const voiceApi = {
  sampleAudioUrl(profileId: string, sampleId: string): string {
    return `${BASE_URL}/v1/voice-profiles/${encodeURIComponent(profileId)}/samples/${encodeURIComponent(sampleId)}/audio`;
  },

  async listProfiles(params?: {
    status?: VoiceProfileStatus;
    search?: string;
  }): Promise<VoiceProfileListResponse> {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.search?.trim()) query.set("search", params.search.trim());
    const qs = query.toString() ? `?${query.toString()}` : "";
    const response = await fetch(`${BASE_URL}/v1/voice-profiles${qs}`, {
      headers: authHeaders({ "Content-Type": "application/json" }),
    });
    if (!response.ok) await parseError(response);
    return response.json() as Promise<VoiceProfileListResponse>;
  },

  async getProfile(profileId: string): Promise<VoiceProfileDetail> {
    const response = await fetch(`${BASE_URL}/v1/voice-profiles/${encodeURIComponent(profileId)}`, {
      headers: authHeaders({ "Content-Type": "application/json" }),
    });
    if (!response.ok) await parseError(response);
    return response.json() as Promise<VoiceProfileDetail>;
  },

  async enrollAudio(
    audio: Blob,
    options?: {
      suggestedName?: string;
      department?: string;
      activateImmediately?: boolean;
      filename?: string;
    },
  ): Promise<VoiceProfileDetail> {
    const query = new URLSearchParams();
    if (options?.suggestedName?.trim()) query.set("suggestedName", options.suggestedName.trim());
    if (options?.department?.trim()) query.set("department", options.department.trim());
    if (options?.activateImmediately) query.set("activateImmediately", "true");
    const qs = query.toString() ? `?${query.toString()}` : "";
    const filename = options?.filename ?? "voice-sample.wav";
    const response = await fetch(`${BASE_URL}/v1/voice-profiles/enroll${qs}`, {
      method: "POST",
      body: audio,
      headers: authHeaders({
        "Content-Type": audio.type || "audio/wav",
        "X-Filename": `UTF-8''${encodeURIComponent(filename)}`,
      }),
    });
    if (!response.ok) await parseError(response);
    return response.json() as Promise<VoiceProfileDetail>;
  },

  async updateProfile(
    profileId: string,
    payload: {
      displayName?: string | null;
      department?: string | null;
      status?: VoiceProfileStatus;
    },
  ): Promise<VoiceProfileDetail> {
    const response = await fetch(`${BASE_URL}/v1/voice-profiles/${encodeURIComponent(profileId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
      headers: authHeaders({ "Content-Type": "application/json" }),
    });
    if (!response.ok) await parseError(response);
    return response.json() as Promise<VoiceProfileDetail>;
  },

  async addSample(profileId: string, audio: Blob, filename = "voice-sample.wav"): Promise<VoiceProfileDetail> {
    const response = await fetch(
      `${BASE_URL}/v1/voice-profiles/${encodeURIComponent(profileId)}/samples`,
      {
        method: "POST",
        body: audio,
        headers: authHeaders({
          "Content-Type": audio.type || "audio/wav",
          "X-Filename": `UTF-8''${encodeURIComponent(filename)}`,
        }),
      },
    );
    if (!response.ok) await parseError(response);
    return response.json() as Promise<VoiceProfileDetail>;
  },

  async deleteSample(profileId: string, sampleId: string): Promise<VoiceProfileDetail> {
    const response = await fetch(
      `${BASE_URL}/v1/voice-profiles/${encodeURIComponent(profileId)}/samples/${encodeURIComponent(sampleId)}`,
      {
        method: "DELETE",
        headers: authHeaders({ "Content-Type": "application/json" }),
      },
    );
    if (!response.ok) await parseError(response);
    return response.json() as Promise<VoiceProfileDetail>;
  },

  async deleteProfile(profileId: string): Promise<void> {
    const response = await fetch(`${BASE_URL}/v1/voice-profiles/${encodeURIComponent(profileId)}`, {
      method: "DELETE",
      headers: authHeaders({ "Content-Type": "application/json" }),
    });
    if (!response.ok) await parseError(response);
  },

  async enrollSpeakerFromMeeting(
    meetingId: string,
    speakerLabel: string,
    payload: {
      voiceProfileId?: string;
      displayName?: string;
      department?: string;
      activateImmediately?: boolean;
    },
  ): Promise<{
    profile: VoiceProfileDetail;
    meetingId: string;
    speakerLabel: string;
    updatedUtterances: number;
  }> {
    const response = await fetch(
      `${BASE_URL}/v1/meetings/${encodeURIComponent(meetingId)}/speakers/${encodeURIComponent(speakerLabel)}/enroll`,
      {
        method: "POST",
        body: JSON.stringify(payload),
        headers: authHeaders({ "Content-Type": "application/json" }),
      },
    );
    if (!response.ok) await parseError(response);
    return response.json() as Promise<{
      profile: VoiceProfileDetail;
      meetingId: string;
      speakerLabel: string;
      updatedUtterances: number;
    }>;
  },
};

/** Chuyển mảng Float32 thu từ AudioContext thành tệp WAV PCM16 mono 16kHz chuẩn. */
export function encodeWavPcm16Mono(samples: Float32Array, inputSampleRate: number): Blob {
  const targetRate = 16000;
  let mono: Float32Array;
  if (inputSampleRate === targetRate) {
    mono = samples;
  } else {
    const ratio = inputSampleRate / targetRate;
    const outLength = Math.max(1, Math.floor(samples.length / ratio));
    mono = new Float32Array(outLength);
    for (let i = 0; i < outLength; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(samples.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      let count = 0;
      for (let j = start; j < end; j++) {
        sum += samples[j];
        count += 1;
      }
      mono[i] = count > 0 ? sum / count : 0;
    }
  }

  const buffer = new ArrayBuffer(44 + mono.length * 2);
  const view = new DataView(buffer);
  const writeStr = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) {
      view.setUint8(offset + i, text.charCodeAt(i));
    }
  };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + mono.length * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, mono.length * 2, true);

  let offset = 44;
  for (let i = 0; i < mono.length; i++) {
    const clamped = Math.max(-1, Math.min(1, mono[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }
  return new Blob([buffer], { type: "audio/wav" });
}
