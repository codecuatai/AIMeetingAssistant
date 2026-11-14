/** Điều khiển phát một nguồn âm thanh độc lập; tự tạm dừng các nguồn khác khi phát. */
"use client";

import { useEffect, useRef, useState } from "react";
import { Pause, Play, RefreshCw, RotateCcw, Volume2 } from "lucide-react";
import styles from "./Workspace.module.css";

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
  const minutes = Math.floor(safeSeconds / 60)
    .toString()
    .padStart(2, "0");
  const remaining = Math.floor(safeSeconds % 60)
    .toString()
    .padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Thanh phát âm thanh chính xác theo mốc thời gian thực. */
export function AudioPlayerBar({
  audioUrl,
  label = "Âm thanh gốc",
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
  const prevAudioUrlRef = useRef(audioUrl);

  useEffect(() => {
    if (prevAudioUrlRef.current !== audioUrl) {
      prevAudioUrlRef.current = audioUrl;
      setAudioError(false);
      setCurrentTime(0);
      setDuration(initialDuration);
      setRefreshedAudioUrl(undefined);
      retryAttemptedUrlRef.current = undefined;
      return;
    }
    const audioDuration = audioRef.current?.duration;
    if ((!audioDuration || !Number.isFinite(audioDuration)) && initialDuration > 0) {
      setDuration(initialDuration);
    }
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

  async function refreshSource(force = false) {
    if (!onRetryAudio) {
      setAudioError(true);
      return;
    }
    if (!force && retryAttemptedUrlRef.current === sourceUrl) {
      setAudioError(true);
      return;
    }
    const resumeAfterRefresh = isPlaying;
    retryAttemptedUrlRef.current = sourceUrl;
    setIsRetryingAudio(true);
    setAudioError(false);
    try {
      const freshUrl = await onRetryAudio();
      if (freshUrl && freshUrl !== sourceUrl) {
        retryAttemptedUrlRef.current = freshUrl;
        setRefreshedAudioUrl(freshUrl);
        setIsPlaying(resumeAfterRefresh);
        return;
      }
      if (freshUrl && force) {
        setRefreshedAudioUrl(freshUrl);
        audioRef.current?.load();
        return;
      }
    } catch {
      // Giữ trạng thái lỗi nếu không thể làm mới liên kết âm thanh.
    } finally {
      setIsRetryingAudio(false);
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

  function cycleRate() {
    setPlaybackRate((rate) => (rate === 1 ? 1.25 : rate === 1.25 ? 1.5 : 1));
  }

  const controls = (
    <>
      <button
        type="button"
        className={styles.playCircle}
        onClick={togglePlayback}
        aria-label={isPlaying ? `Tạm dừng ${label}` : `Phát ${label}`}
        disabled={disabled || !sourceUrl}
      >
        {isPlaying ? <Pause size={16} /> : <Play size={16} style={{ marginLeft: 2 }} />}
      </button>

      <button
        type="button"
        className={`${styles.audioBtn} ${styles.audioRewind}`}
        onClick={() => seekTo(currentTime - 10)}
        title="Tua lại 10 giây"
        aria-label={`Tua lại ${label} 10 giây`}
        disabled={disabled || !sourceUrl}
      >
        <RotateCcw size={13} />
        <span>10s</span>
      </button>

      <div className={styles.scrubberWrap}>
        <div className={styles.scrubberTop}>
          <span className={styles.scrubberLabel}>
            <Volume2 size={12} style={{ verticalAlign: "-2px", marginRight: 5 }} />
            {disabled ? "Chưa sẵn sàng phát âm thanh" : isPlaying ? `Đang phát · ${label}` : label}
          </span>
          <span className={styles.scrubberTime}>
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
        </div>

        <div className={styles.rangeTrack}>
          <input
            type="range"
            min={0}
            max={duration > 0 ? duration : 100}
            step={0.1}
            value={duration > 0 ? Math.min(currentTime, duration) : 0}
            disabled={disabled || !sourceUrl || duration <= 0}
            aria-label={`Thanh tiến độ ${label}`}
            className={styles.rangeInput}
            onChange={(event) => seekTo(Number(event.target.value))}
          />
        </div>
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
          onError={() => {
            setIsPlaying(false);
            void refreshSource(false);
          }}
          onPlay={(event) => {
            pauseOtherPlayers(event.currentTarget);
            setIsPlaying(true);
            setAudioError(false);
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
        title="Thay đổi tốc độ phát"
        className={styles.audioBtn}
        disabled={disabled || !sourceUrl}
      >
        {playbackRate}x
      </button>

      {variant === "default" && (
        <div className={`${styles.audioStatusChip} ${audioError ? styles.isError : ""}`}>
          {isRetryingAudio ? (
            <span>Đang kết nối lại...</span>
          ) : audioError ? (
            <>
              <span>Lỗi tải âm thanh</span>
              {onRetryAudio && (
                <button
                  type="button"
                  className={styles.audioBtn}
                  onClick={() => void refreshSource(true)}
                  title="Thử tải lại đường dẫn âm thanh"
                >
                  <RefreshCw size={11} />
                  <span>Thử lại</span>
                </button>
              )}
            </>
          ) : sourceUrl ? (
            <span>{sourceUrl.startsWith("blob:") ? "Bản thu cục bộ" : "Sẵn sàng"}</span>
          ) : (
            <span>Chưa có âm thanh</span>
          )}
        </div>
      )}
    </>
  );

  if (variant === "compact") {
    return (
      <div className={styles.audioCompact} role="region" aria-label={`Điều khiển ${label}`}>
        {controls}
      </div>
    );
  }

  return (
    <footer className={styles.audioDock} aria-label={`Điều khiển ${label}`}>
      <div className={styles.audioDockInner}>{controls}</div>
    </footer>
  );
}
