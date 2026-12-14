"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  PROMO_DURATION,
  PROMO_SCENES,
  PromoAspect,
  PromoStage,
} from "@/components/PromoStage";
import { VerityWordmark } from "@/components/VerityWordmark";
import { PromoAudioEngine } from "@/lib/promoAudio";

declare global {
  interface Window {
    __setPromoTime?: (sec: number) => void;
    __promoReady?: boolean;
  }
}

export default function VerityPromoPage() {
  const [renderMode, setRenderMode] = useState<boolean>(false);
  const [aspect, setAspect] = useState<PromoAspect>("16:9");
  const [time, setTime] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(true);
  const [loop, setLoop] = useState<boolean>(true);
  const [soundOn, setSoundOn] = useState<boolean>(false);
  const [cleanMode, setCleanMode] = useState<boolean>(false);
  const [recording, setRecording] = useState<boolean>(false);
  const [recordError, setRecordError] = useState<string | null>(null);

  const stageRef = useRef<HTMLDivElement | null>(null);
  const audioRef = useRef<PromoAudioEngine | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recordingRef = useRef<boolean>(false);
  const timeRef = useRef<number>(0);

  useEffect(() => {
    audioRef.current = new PromoAudioEngine();
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const reqAspect = params.get("aspect");
      if (reqAspect === "9:16" || reqAspect === "16:9") {
        setAspect(reqAspect);
      }
      if (params.get("render") === "1") {
        setRenderMode(true);
        setPlaying(false);
        setCleanMode(true);
        window.__setPromoTime = (sec: number) => {
          const clamped = Math.max(0, Math.min(PROMO_DURATION, sec));
          timeRef.current = clamped;
          setTime(clamped);
        };
        window.__promoReady = true;
      }
    }
    return () => {
      audioRef.current?.dispose();
    };
  }, []);

  const stopRecording = useCallback(() => {
    recordingRef.current = false;
    setRecording(false);
    setCleanMode(false);
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
  }, []);

  // 60fps requestAnimationFrame master clock
  useEffect(() => {
    if (!playing) return;

    let rafId = 0;
    let lastTs = performance.now();

    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - lastTs) / 1000);
      lastTs = now;

      let next = timeRef.current + dt;
      if (next >= PROMO_DURATION) {
        if (recordingRef.current) {
          timeRef.current = PROMO_DURATION;
          setTime(PROMO_DURATION);
          setPlaying(false);
          stopRecording();
          return;
        }
        if (loop) {
          next = 0;
          audioRef.current?.resetCues();
        } else {
          timeRef.current = PROMO_DURATION;
          setTime(PROMO_DURATION);
          setPlaying(false);
          return;
        }
      }

      timeRef.current = next;
      setTime(next);
      audioRef.current?.syncTime(next);
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [playing, loop, stopRecording]);

  const handleSeek = useCallback((nextTime: number) => {
    const clamped = Math.max(0, Math.min(PROMO_DURATION, nextTime));
    timeRef.current = clamped;
    setTime(clamped);
    audioRef.current?.resetCues();
  }, []);

  const handleReplay = useCallback(() => {
    handleSeek(0);
    setPlaying(true);
  }, [handleSeek]);

  const handleToggleSound = useCallback(() => {
    setSoundOn((prev) => {
      const next = !prev;
      audioRef.current?.setEnabled(next);
      return next;
    });
  }, []);

  // Keyboard shortcuts: Space (play/pause), R (replay), F (clean presentation mode), Escape (exit)
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.code === "Space") {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.key === "r" || e.key === "R") {
        handleReplay();
      } else if (e.key === "f" || e.key === "F") {
        setCleanMode((c) => !c);
      } else if (e.key === "Escape") {
        setCleanMode(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [handleReplay]);

  async function handleStartRecord() {
    setRecordError(null);
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getDisplayMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setRecordError(
        "Direct tab recording is not supported in this browser. Press F for Clean Mode and use OBS or Windows Snipping Tool."
      );
      return;
    }

    try {
      const displayOpts = {
        video: { frameRate: 60 },
        audio: false,
        preferCurrentTab: true,
      } as MediaStreamConstraints;

      const stream = await navigator.mediaDevices.getDisplayMedia(displayOpts);
      streamRef.current = stream;

      const mp4Preferred = [
        "video/mp4;codecs=avc1.42E01E",
        "video/mp4;codecs=avc1",
        "video/mp4",
      ].find((m) => MediaRecorder.isTypeSupported(m));
      const mimeType =
        mp4Preferred ||
        (MediaRecorder.isTypeSupported("video/webm;codecs=vp9")
          ? "video/webm;codecs=vp9"
          : "video/webm");
      const fileExt = mp4Preferred ? "mp4" : "webm";
      const chunks: BlobPart[] = [];
      const recorder = new MediaRecorder(stream, {
        mimeType,
        videoBitsPerSecond: 10_000_000,
      });

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      recorder.onstop = () => {
        if (chunks.length > 0) {
          const blob = new Blob(chunks, { type: mimeType });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `verity-promo-${aspect === "9:16" ? "9x16" : "16x9"}.${fileExt}`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(url), 1500);
        }
      };

      stream.getVideoTracks()[0]?.addEventListener("ended", () => {
        if (recordingRef.current) stopRecording();
      });

      recorderRef.current = recorder;
      recordingRef.current = true;
      setRecording(true);
      setCleanMode(true);
      setLoop(false);
      handleSeek(0);

      recorder.start(250);
      setPlaying(true);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Recording canceled.";
      if (!msg.toLowerCase().includes("cancel") && !msg.toLowerCase().includes("permission")) {
        setRecordError(msg);
      }
      stopRecording();
    }
  }

  const activeScene =
    PROMO_SCENES.find((s) => time >= s.start && time < s.end) ??
    PROMO_SCENES[PROMO_SCENES.length - 1];

  if (renderMode) {
    return <PromoStage time={time} aspect={aspect} fullBleed />;
  }

  return (
    <div className="min-h-screen bg-canvas text-ink flex flex-col">
      {/* Top Studio Header (hidden in Clean Presentation Mode) */}
      {!cleanMode && (
        <header className="h-14 shrink-0 border-b border-border bg-canvas/95 backdrop-blur-sm px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <VerityWordmark size="md" />
            <span className="h-4 w-px bg-border" aria-hidden="true" />
            <span className="font-label text-label-md text-ink-secondary">
              Apple-Style Motion Ad Studio
            </span>
          </div>

          {/* Aspect Ratio Switcher */}
          <div className="inline-flex items-center p-0.5 rounded-full bg-surface border border-border">
            {(["16:9", "9:16"] as PromoAspect[]).map((ratio) => (
              <button
                key={ratio}
                type="button"
                onClick={() => setAspect(ratio)}
                className={`px-3.5 py-1 rounded-full font-label text-[12px] transition-colors ${
                  aspect === ratio
                    ? "bg-card text-ink border border-border shadow-editorial"
                    : "text-ink-secondary hover:text-ink"
                }`}
              >
                {ratio === "16:9" ? "16:9 Widescreen" : "9:16 Reels / TikTok"}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setCleanMode(true)}
              className="px-3 py-1.5 rounded-full bg-surface border border-border font-label text-label-md text-ink hover:border-border-strong transition-colors"
            >
              Clean View (F)
            </button>
            {recording ? (
              <button
                type="button"
                onClick={stopRecording}
                className="px-4 py-1.5 rounded-full bg-status-error text-canvas font-label text-label-md transition-colors"
              >
                ■ Stop Recording
              </button>
            ) : (
              <button
                type="button"
                onClick={handleStartRecord}
                className="px-4 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md transition-colors"
              >
                ● Record Video
              </button>
            )}
            <Link
              href="/"
              className="px-3 py-1.5 rounded-full text-ink-secondary hover:text-ink font-label text-label-md transition-colors"
            >
              ← App
            </Link>
          </div>
        </header>
      )}

      {/* Main Stage Viewport */}
      <main
        className={`flex-1 flex flex-col items-center justify-center ${
          cleanMode ? "p-4 sm:p-8" : "p-6 gap-5"
        }`}
      >
        {cleanMode && !recording && (
          <button
            type="button"
            onClick={() => setCleanMode(false)}
            className="fixed top-4 right-5 z-40 px-3 py-1 rounded-full bg-card/90 border border-border font-label text-[11.5px] text-ink-secondary hover:text-ink transition-colors"
          >
            Exit Clean View (Esc)
          </button>
        )}

        {recordError && !cleanMode && (
          <div className="max-w-xl rounded-md bg-status-warning-bg border border-status-warning/30 px-4 py-2 font-body text-body-sm text-status-warning">
            {recordError}
          </div>
        )}

        {/* The 60fps Apple Kinetic Motion Stage */}
        <PromoStage time={time} aspect={aspect} stageRef={stageRef} />

        {/* Editorial Timeline & Scene Scrubber (hidden in Clean Mode) */}
        {!cleanMode && (
          <section className="w-full max-w-[1060px] bg-card rounded-lg border border-border shadow-editorial p-4 space-y-3.5">
            {/* Scrubber Row */}
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => {
                  if (time >= PROMO_DURATION - 0.05) {
                    handleReplay();
                  } else {
                    setPlaying((p) => !p);
                  }
                }}
                className="px-4 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md min-w-[82px] transition-colors"
              >
                {playing ? "Pause" : "Play"}
              </button>

              <button
                type="button"
                onClick={handleReplay}
                className="px-3 py-1.5 rounded-full bg-surface border border-border font-label text-label-md text-ink hover:border-border-strong transition-colors"
              >
                Replay
              </button>

              <button
                type="button"
                onClick={handleToggleSound}
                className={`px-3 py-1.5 rounded-full border font-label text-label-md transition-colors ${
                  soundOn
                    ? "bg-sage-soft border-sage/35 text-sage"
                    : "bg-surface border-border text-ink-secondary hover:text-ink"
                }`}
              >
                {soundOn ? "♪ Sound On" : "♪ Sound Off"}
              </button>

              <button
                type="button"
                onClick={() => setLoop((v) => !v)}
                className={`px-3 py-1.5 rounded-full border font-label text-label-md transition-colors ${
                  loop
                    ? "bg-sage-soft border-sage/35 text-sage"
                    : "bg-surface border-border text-ink-secondary hover:text-ink"
                }`}
              >
                Loop {loop ? "On" : "Off"}
              </button>

              <div className="flex-1 min-w-[180px] flex items-center gap-3">
                <input
                  type="range"
                  min={0}
                  max={PROMO_DURATION}
                  step={0.05}
                  value={time}
                  onChange={(e) => handleSeek(parseFloat(e.target.value))}
                  aria-label="Timeline scrubber"
                  className="w-full accent-[#4A5D4E] cursor-pointer"
                />
                <span className="font-mono text-mono-sm text-ink-secondary tabular-nums shrink-0">
                  {time.toFixed(1)}s / {PROMO_DURATION.toFixed(0)}s
                </span>
              </div>
            </div>

            {/* 6 Scene Beat Pills */}
            <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-border">
              {PROMO_SCENES.map((scene) => {
                const isActive = activeScene.id === scene.id;
                return (
                  <button
                    key={scene.id}
                    type="button"
                    onClick={() => handleSeek(scene.start + 0.05)}
                    className={`px-3 py-1 rounded-full font-label text-[11.5px] border transition-colors ${
                      isActive
                        ? "bg-sage-soft border-sage/35 text-sage"
                        : "bg-surface border-border text-ink-secondary hover:text-ink"
                    }`}
                  >
                    {scene.label}
                  </button>
                );
              })}
              <span className="ml-auto font-body text-[11.5px] text-ink-muted">
                Keys: Space play · R replay · F clean fullscreen
              </span>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
