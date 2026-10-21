/** Điều khiển phát audio và điều hướng theo thời gian. */
"use client";

import { useEffect, useRef, useState } from "react";
import { Play, Pause, Volume2, RotateCcw } from "lucide-react";

/** Định nghĩa dữ liệu audio player bar props truyền giữa các thành phần. */
interface AudioPlayerBarProps {
  isPlaying: boolean;
  onTogglePlay: () => void;
  currentTime: number;
  duration: number;
  onSeek: (seconds: number) => void;
  audioUrl?: string;
  onDurationChange?: (seconds: number) => void;
  disabled?: boolean;
}

/** Định dạng số giây thành mốc thời gian dễ đọc. */
function formatTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Điều khiển audio, tốc độ phát và vị trí nghe. */
export function AudioPlayerBar({
  isPlaying,
  onTogglePlay,
  currentTime,
  duration,
  onSeek,
  audioUrl,
  onDurationChange,
  disabled = false,
}: AudioPlayerBarProps) {
  const [playbackRate, setPlaybackRate] = useState<1 | 1.25 | 1.5>(1);
  const [audioError, setAudioError] = useState(false);
  const audioRef = useRef<HTMLAudioElement>(null);

  useEffect(() => {
    setAudioError(false);
    const audio = audioRef.current;
    if (!audio || !audioUrl || disabled) return;
    audio.playbackRate = playbackRate;
    if (isPlaying) void audio.play().catch(() => undefined);
    else audio.pause();
  }, [audioUrl, disabled, isPlaying, playbackRate]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !audioUrl || disabled || !Number.isFinite(currentTime)) return;
    // Timeupdate is emitted while playback is running. Only seek when the
    // requested position differs materially; otherwise setting currentTime on
    // every event makes the browser fight its own playback clock.
    if (Math.abs(audio.currentTime - currentTime) > 0.25) {
      audio.currentTime = Math.max(0, currentTime);
    }
  }, [audioUrl, currentTime, disabled]);

  /** Chuyển lần lượt qua các tốc độ phát audio. */
  const cycleRate = () => {
    if (playbackRate === 1) setPlaybackRate(1.25);
    else if (playbackRate === 1.25) setPlaybackRate(1.5);
    else setPlaybackRate(1);
  };

  /** Phát hoặc tạm dừng audio hiện tại. */
  const togglePlayback = () => {
    if (disabled) return;
    if (audioUrl && audioRef.current) {
      if (isPlaying) audioRef.current.pause();
      else void audioRef.current.play().catch(() => undefined);
    }
    onTogglePlay();
  };

  /** Tua audio đến vị trí được chọn trên dạng sóng. */
  const handleWaveformClick = (event: React.MouseEvent<HTMLButtonElement>) => {
    if (disabled || duration <= 0) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    onSeek(Math.floor(ratio * duration));
  };

  /** Tua lùi audio 10 giây. */
  const rewind10 = () => {
    if (disabled) return;
    onSeek(Math.max(0, currentTime - 10));
  };

  return (
    <footer className="audio-player panel-surface" aria-label="Thanh phát ghi âm">
      <button
        className="play-button"
        onClick={togglePlayback}
        aria-label={isPlaying ? "Tạm dừng ghi âm" : "Phát ghi âm"}
        type="button"
        disabled={disabled}
      >
        {isPlaying ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: "2px" }} />}
      </button>

      <button
        className="rewind-button"
        type="button"
        onClick={rewind10}
        title="Tua lại 10 giây"
        disabled={disabled}
      >
        <RotateCcw size={14} />
      </button>

      <div className="audio-track">
        <div className="audio-track-top">
          <strong className="audio-track-title">
            <Volume2 size={13} color={disabled ? "var(--muted)" : "var(--brand)"} />
            {disabled ? "Chưa có tệp audio để phát" : isPlaying ? "Đang phát audio gốc" : "Audio gốc"}
          </strong>
          <span>
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
        </div>

        <button
          className={`waveform ${disabled ? "disabled" : ""}`}
          onClick={handleWaveformClick}
          aria-label="Chọn vị trí trong bản ghi âm"
          type="button"
          disabled={disabled}
        >
          {duration > 0 && Array.from({ length: 96 }, (_, index) => {
            const played = index / 96 < currentTime / duration;
            // Generate a natural-looking audio waveform height pattern
            const barHeight = 10 + ((index * 23 + (index % 5) * 11) % 22);
            return (
              <span
                key={index}
                className={played ? "played" : ""}
                style={{ height: `${barHeight}px` }}
              />
            );
          })}
        </button>
      </div>

      {audioUrl && (
        <audio
          ref={audioRef}
          src={audioUrl}
          preload="auto"
          onLoadedMetadata={(event) => {
            const loadedDuration = event.currentTarget.duration;
            onDurationChange?.(loadedDuration);
            if (Number.isFinite(loadedDuration) && currentTime > loadedDuration) onSeek(0);
          }}
          onError={() => setAudioError(true)}
          onTimeUpdate={(event) => {
            const nextTime = event.currentTarget.currentTime;
            if (Number.isFinite(nextTime)) {
              const cappedTime = duration > 0 ? Math.min(nextTime, duration) : nextTime;
              onSeek(cappedTime);
            }
          }}
          onEnded={() => {
            onSeek(0);
            if (isPlaying) onTogglePlay();
          }}
          aria-label="Audio cuộc họp"
        />
      )}

      <button
        type="button"
        onClick={cycleRate}
        title="Tốc độ phát"
        className="playback-rate-button"
        disabled={disabled}
      >
        {playbackRate}x
      </button>

      <span className={`audio-status ${disabled || audioError ? "unavailable" : ""}`}>
        <i /> {audioError ? "Không thể tải audio" : audioUrl ? (audioUrl.startsWith("blob:") ? "Audio vừa ghi" : "Audio từ kho lưu trữ") : "Chưa có audio"}
      </span>
    </footer>
  );
}
