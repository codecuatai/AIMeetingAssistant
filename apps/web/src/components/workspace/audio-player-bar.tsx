/** Điều khiển một nguồn audio độc lập; các nguồn khác tự dừng khi phát nguồn này. */
"use client";

import { useEffect, useRef, useState } from "react";
import { Play, Pause, Volume2, RotateCcw } from "lucide-react";

interface AudioPlayerBarProps {
  audioUrl?: string;
  label?: string;
  disabled?: boolean;
  playerId?: string;
  preload?: "auto" | "metadata" | "none";
  variant?: "default" | "compact";
  initialDuration?: number;
  onDurationChange?: (seconds: number) => void;
  onRetryAudio?: () => Promise<string | undefined>;
}

function formatTime(seconds: number): string {
  const safeSeconds = Number.isFinite(seconds) && seconds > 0 ? seconds : 0;
  const minutes = Math.floor(safeSeconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(safeSeconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Mỗi instance sở hữu nguồn, tiến độ và điều khiển riêng; phát sẽ dừng các nguồn còn lại. */
export function AudioPlayerBar({
  audioUrl,
  label = "Audio gốc",
  disabled = false,
  playerId,
  preload = "auto",
  variant = "default",
  initialDuration = 0,
  onDurationChange,
  onRetryAudio,
}: AudioPlayerBarProps) {
  const [playbackRate, setPlaybackRate] = useState<1 | 1.25 | 1.5>(1);
  const [audioError, setAudioError] = useState(false);
  const [isRetryingAudio, setIsRetryingAudio] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(initialDuration);
  const [refreshedAudioUrl, setRefreshedAudioUrl] = useState<string>();
  const audioRef = useRef<HTMLAudioElement>(null);
  const retryAttemptedUrlRef = useRef<string | undefined>(undefined);
  const sourceUrl = refreshedAudioUrl ?? audioUrl;

  useEffect(() => {
    setAudioError(false);
    setCurrentTime(0);
    setDuration(initialDuration);
    setRefreshedAudioUrl(undefined);
  }, [audioUrl, initialDuration]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (!sourceUrl || disabled) {
      audio.pause();
      return;
    }
    audio.playbackRate = playbackRate;
    if (isPlaying) void audio.play().catch(() => setIsPlaying(false));
    else audio.pause();
  }, [sourceUrl, disabled, isPlaying, playbackRate]);

  async function handleAudioError() {
    const resumeAfterRefresh = isPlaying;
    setIsPlaying(false);
    if (sourceUrl && onRetryAudio && retryAttemptedUrlRef.current !== sourceUrl) {
      retryAttemptedUrlRef.current = sourceUrl;
      setIsRetryingAudio(true);
      try {
        const freshUrl = await onRetryAudio();
        if (freshUrl && freshUrl !== sourceUrl) {
          retryAttemptedUrlRef.current = freshUrl;
          setRefreshedAudioUrl(freshUrl);
          setIsPlaying(resumeAfterRefresh);
          return;
        }
      } catch {
        // Keep the error visible if the source cannot be refreshed.
      } finally {
        setIsRetryingAudio(false);
      }
    }
    setAudioError(true);
  }

  function pauseOtherPlayers(current: HTMLAudioElement) {
    document.querySelectorAll<HTMLAudioElement>("audio[data-meeting-audio]").forEach((audio) => {
      if (audio !== current) audio.pause();
    });
  }

  function togglePlayback() {
    const audio = audioRef.current;
    if (!audio || disabled) return;
    if (audio.paused) void audio.play().catch(() => setIsPlaying(false));
    else audio.pause();
  }

  function seekTo(seconds: number) {
    const audio = audioRef.current;
    if (!audio || disabled || !Number.isFinite(seconds)) return;
    const next = Math.max(0, Math.min(duration || seconds, seconds));
    audio.currentTime = next;
    setCurrentTime(next);
  }

  function handleWaveformClick(event: React.MouseEvent<HTMLButtonElement>) {
    if (disabled || duration <= 0) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    seekTo(ratio * duration);
  }

  function cycleRate() {
    setPlaybackRate((rate) => rate === 1 ? 1.25 : rate === 1.25 ? 1.5 : 1);
  }

  return (
    <footer className={`audio-player ${variant === "compact" ? "is-compact" : "panel-surface"}`} aria-label={`Điều khiển ${label}`}>
      <button
        className="play-button"
        onClick={togglePlayback}
        aria-label={isPlaying ? `Tạm dừng ${label}` : `Phát ${label}`}
        type="button"
        disabled={disabled || !sourceUrl}
      >
        {isPlaying ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: "2px" }} />}
      </button>

      <button
        className="rewind-button"
        type="button"
        onClick={() => seekTo(currentTime - 10)}
        title="Tua lại 10 giây"
        aria-label={`Tua lại ${label} 10 giây`}
        disabled={disabled || !sourceUrl}
      >
        <RotateCcw size={14} />
      </button>

      <div className="audio-track">
        <div className="audio-track-top">
          <strong className="audio-track-title">
            <Volume2 size={13} color={disabled ? "var(--muted)" : "var(--brand)"} />
            {disabled ? "Chưa sẵn sàng phát audio" : isPlaying ? `Đang phát · ${label}` : label}
          </strong>
          <span>{formatTime(currentTime)} / {formatTime(duration)}</span>
        </div>

        <button
          className={`waveform ${disabled || !sourceUrl ? "disabled" : ""}`}
          onClick={handleWaveformClick}
          aria-label={`Chọn vị trí trong ${label}`}
          type="button"
          disabled={disabled || !sourceUrl}
        >
          {duration > 0 && Array.from({ length: 96 }, (_, index) => (
            <span
              key={index}
              className={index / 96 < currentTime / duration ? "played" : ""}
              style={{ height: `${10 + ((index * 23 + (index % 5) * 11) % 22)}px` }}
            />
          ))}
        </button>
      </div>

      {sourceUrl && (
        <audio
          ref={audioRef}
          id={playerId}
          data-meeting-audio="true"
          src={sourceUrl}
          preload={preload}
          onLoadedMetadata={(event) => {
            const loadedDuration = event.currentTarget.duration;
            if (Number.isFinite(loadedDuration) && loadedDuration > 0) {
              setDuration(loadedDuration);
              onDurationChange?.(loadedDuration);
            }
          }}
          onError={() => { void handleAudioError(); }}
          onPlay={(event) => {
            pauseOtherPlayers(event.currentTarget);
            setIsPlaying(true);
            retryAttemptedUrlRef.current = undefined;
          }}
          onPause={() => setIsPlaying(false)}
          onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime)}
          onEnded={() => {
            setCurrentTime(0);
            setIsPlaying(false);
          }}
          aria-label={`Audio ${label}`}
        />
      )}

      <button
        type="button"
        onClick={cycleRate}
        title="Tốc độ phát"
        className="playback-rate-button"
        disabled={disabled || !sourceUrl}
      >
        {playbackRate}x
      </button>

      <span className={`audio-status ${disabled || audioError ? "unavailable" : ""}`}>
        <i /> {isRetryingAudio ? "Đang tải lại audio…" : audioError ? "Không thể tải audio" : sourceUrl ? (sourceUrl.startsWith("blob:") ? "Audio vừa ghi" : "Audio đã sẵn sàng") : "Chưa có audio"}
      </span>
    </footer>
  );
}
