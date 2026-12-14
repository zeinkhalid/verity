/**
 * Minimalist Web Audio API sound design for the 60-second verity Apple-style product film.
 * Soft Rhodes/marimba harmonics & subtle tactile cues synced to all 8 acts.
 */

export class PromoAudioEngine {
  private ctx: AudioContext | null = null;
  private enabled = false;
  private triggered = new Set<string>();

  public isEnabled(): boolean {
    return this.enabled;
  }

  public setEnabled(next: boolean): void {
    this.enabled = next;
    if (next) this.ensureContext();
  }

  public resetCues(): void {
    this.triggered.clear();
  }

  private ensureContext(): AudioContext | null {
    if (typeof window === "undefined") return null;
    if (!this.ctx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext })
          .webkitAudioContext;
      if (!AudioCtx) return null;
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === "suspended") {
      void this.ctx.resume();
    }
    return this.ctx;
  }

  private playTone(
    freq: number,
    duration: number,
    gainPeak: number,
    type: OscillatorType = "sine",
    delaySec = 0
  ): void {
    if (!this.enabled) return;
    const ctx = this.ensureContext();
    if (!ctx) return;

    const now = ctx.currentTime + delaySec;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);

    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(gainPeak, now + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration + 0.02);
  }

  private playChord(freqs: number[], duration = 1.8, gainEach = 0.028): void {
    freqs.forEach((f, i) => this.playTone(f, duration, gainEach, "sine", i * 0.035));
  }

  public syncTime(t: number): void {
    if (!this.enabled) return;

    const cues: [string, number, () => void][] = [
      // Act 1: Problem & Hook (0-6s)
      ["a1_1", 0.3, () => this.playTone(220.0, 0.28, 0.04, "triangle")],
      ["a1_2", 1.15, () => this.playTone(261.63, 0.28, 0.04, "triangle")],
      ["a1_3", 2.0, () => this.playTone(293.66, 0.28, 0.04, "triangle")],
      ["a1_4", 2.85, () => this.playTone(329.63, 0.3, 0.045, "triangle")],
      ["a1_drop", 3.9, () => this.playChord([261.63, 392.0, 493.88], 1.7, 0.03)],

      // Act 2: Handwritten verity reveal (6-11.5s)
      ["a2_ink", 6.2, () => this.playChord([220.0, 329.63, 415.3, 523.25], 2.6, 0.026)],
      ["a2_dot", 7.8, () => this.playTone(880.0, 0.4, 0.02, "sine")],

      // Act 3: Full Workspace & Multimodal Drop (11.5-20s)
      ["a3_ui", 11.7, () => this.playChord([261.63, 329.63, 392.0], 1.4, 0.024)],
      ["a3_1", 13.0, () => this.playTone(440.0, 0.2, 0.032, "sine")],
      ["a3_2", 13.8, () => this.playTone(523.25, 0.2, 0.032, "sine")],
      ["a3_3", 14.6, () => this.playTone(587.33, 0.2, 0.032, "sine")],
      ["a3_4", 15.4, () => this.playTone(659.25, 0.3, 0.038, "sine")],
      ["a3_ok", 16.6, () => this.playChord([293.66, 440.0, 587.33], 1.5, 0.024)],

      // Act 4: Ask Notes + Contradiction Catch (20-31s)
      ["a4_send", 22.8, () => this.playTone(523.25, 0.22, 0.035, "sine")],
      ["a4_c1", 23.6, () => this.playTone(440.0, 0.25, 0.03, "sine")],
      ["a4_dispute", 25.0, () => this.playChord([293.66, 440.0, 523.25], 1.3, 0.03)],
      ["a4_hl", 27.2, () => this.playTone(587.33, 0.55, 0.032, "sine")],

      // Act 5: Quiz + 3D Flashcards (31-40s)
      ["a5_quiz", 31.3, () => this.playChord([261.63, 329.63, 392.0], 1.0, 0.024)],
      ["a5_pick", 33.0, () => this.playTone(659.25, 0.35, 0.04, "triangle")],
      ["a5_fc", 35.6, () => this.playTone(523.25, 0.28, 0.035, "sine")],
      ["a5_flip", 36.8, () => this.playChord([329.63, 493.88, 659.25], 1.1, 0.028)],

      // Act 6: Study Sheet + Writing Studio (40-48s)
      ["a6_sheet", 40.3, () => this.playTone(440.0, 0.3, 0.032, "sine")],
      ["a6_write", 42.6, () => this.playTone(523.25, 0.3, 0.032, "sine")],
      ["a6_polish", 44.2, () => this.playChord([261.63, 392.0, 523.25, 659.25], 1.8, 0.026)],

      // Act 7: Neural Benchmark Proof (48-54.5s)
      ["a7_1", 48.3, () => this.playTone(329.63, 0.35, 0.035, "triangle")],
      ["a7_2", 49.0, () => this.playTone(392.0, 0.35, 0.035, "triangle")],
      ["a7_3", 49.7, () => this.playTone(493.88, 0.35, 0.035, "triangle")],
      ["a7_4", 50.4, () => this.playTone(587.33, 0.55, 0.04, "triangle")],

      // Act 8: Keynote Finale (54.5-60s)
      ["a8_end", 54.8, () => this.playChord([196.0, 293.66, 392.0, 493.88, 587.33], 4.2, 0.025)],
    ];

    for (const [id, cueTime, fn] of cues) {
      if (t >= cueTime && t < cueTime + 0.35 && !this.triggered.has(id)) {
        this.triggered.add(id);
        fn();
      }
    }
  }

  public dispose(): void {
    if (this.ctx) {
      void this.ctx.close();
      this.ctx = null;
    }
  }
}
