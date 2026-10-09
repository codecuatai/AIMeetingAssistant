"use client";

import { useEffect, useRef, useState } from "react";
import { Play, Pause, Volume2, RotateCcw } from "lucide-react";

interface AudioPlayerBarProps {
  isPlaying: boolean;
  onTogglePlay: () => void;
  currentTime: number;
  duration: number;
  onSeek: (seconds: number) => void;
  audioUrl?: string;
  onDurationChange?: (seconds: number) => void;
}

function formatTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

export function AudioPlayerBar({
  isPlaying,
  onTogglePlay,
  currentTime,
  duration,
  onSeek,
  audioUrl,
  onDurationChange,
}: AudioPlayerBarProps) {
  const [playbackRate, setPlaybackRate] = useState<1 | 1.25 | 1.5>(1);
  const audioRef = useRef<HTMLAudioElement>(null);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !audioUrl) return;
    audio.currentTime = currentTime;
    audio.playbackRate = playbackRate;
    if (isPlaying) void audio.play().catch(() => undefined);
    else audio.pause();
  }, [audioUrl, currentTime, isPlaying, playbackRate]);

  const cycleRate = () => {
    if (playbackRate === 1) setPlaybackRate(1.25);
    else if (playbackRate === 1.25) setPlaybackRate(1.5);
    else setPlaybackRate(1);
  };

  const togglePlayback = () => {
    if (audioUrl && audioRef.current) {
      if (isPlaying) audioRef.current.pause();
      else void audioRef.current.play().catch(() => undefined);
    }
    onTogglePlay();
  };

  const handleWaveformClick = (event: React.MouseEvent<HTMLButtonElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    onSeek(Math.floor(ratio * duration));
  };

  const rewind10 = () => {
    onSeek(Math.max(0, currentTime - 10));
  };

  return (
    <footer className="audio-player panel-surface" aria-label="Thanh phát ghi âm">
      <button
        className="play-button"
        onClick={togglePlayback}
        aria-label={isPlaying ? "Tạm dừng ghi âm" : "Phát ghi âm"}
        type="button"
      >
        {isPlaying ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: "2px" }} />}
      </button>

      <button
        type="button"
        onClick={rewind10}
        title="Tua lại 10 giây"
        style={{
          width: "30px",
          height: "30px",
          display: "grid",
          placeItems: "center",
          borderRadius: "8px",
          color: "var(--muted)",
          border: "1px solid var(--border)",
        }}
      >
        <RotateCcw size={14} />
      </button>

      <div className="audio-track">
        <div className="audio-track-top">
          <strong style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
            <Volume2 size={13} color="var(--brand)" />
            {isPlaying ? "Đang phát ghi âm cuộc họp" : "Ghi âm cuộc họp (Chất lượng cao)"}
          </strong>
          <span>
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
        </div>

        <button
          className="waveform"
          onClick={handleWaveformClick}
          aria-label="Chọn vị trí trong bản ghi âm"
          type="button"
        >
          {Array.from({ length: 96 }, (_, index) => {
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
          preload="metadata"
          onLoadedMetadata={(event) => onDurationChange?.(event.currentTarget.duration)}
          onTimeUpdate={(event) => onSeek(event.currentTarget.currentTime)}
          onEnded={() => onTogglePlay()}
          aria-label="Audio cuộc họp"
        />
      )}

      <button
        type="button"
        onClick={cycleRate}
        title="Tốc độ phát"
        style={{
          padding: "4px 8px",
          borderRadius: "6px",
          border: "1px solid var(--border)",
          fontSize: "11px",
          fontWeight: 700,
          color: "var(--text-secondary)",
          background: "var(--surface)",
        }}
      >
        {playbackRate}x
      </button>

      <span className="audio-status">
        <i /> {audioUrl ? "Audio từ kho lưu trữ" : "Chưa có audio"}
      </span>
    </footer>
  );
}
