/**
 * Minimalist Web Audio API sound design for the verity Apple-style motion ad.
 * Zero external audio assets — pure soft harmonic tones & subtle tactile clicks
 * synchronized to the 30-second timeline.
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
    if (next) {
      this.ensureContext();
    }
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

  private playChord(freqs: number[], duration = 1.6, gainEach = 0.032): void {
    freqs.forEach((f, i) => this.playTone(f, duration, gainEach, "sine", i * 0.035));
  }

  public syncTime(t: number): void {
    if (!this.enabled) return;

    const cues: [string, number, () => void][] = [
      // Scene 1: Kinetic tactile clicks
      ["s1_1", 0.35, () => this.playTone(261.63, 0.22, 0.045, "triangle")],
      ["s1_2", 1.15, () => this.playTone(329.63, 0.22, 0.045, "triangle")],
      ["s1_3", 1.95, () => this.playTone(392.0, 0.24, 0.045, "triangle")],
      ["s1_drop", 2.95, () => this.playChord([261.63, 392.0, 493.88], 1.3, 0.032)],

      // Scene 2: Handwritten verity reveal warm major 7th bloom
      ["s2_reveal", 4.65, () => this.playChord([220.0, 329.63, 415.3, 523.25], 2.0, 0.026)],
      ["s2_dot", 6.1, () => this.playTone(880.0, 0.35, 0.022, "sine")],

      // Scene 3: Multimodal magnetic card snaps
      ["s3_1", 9.4, () => this.playTone(440.0, 0.16, 0.035, "sine")],
      ["s3_2", 9.85, () => this.playTone(523.25, 0.16, 0.035, "sine")],
      ["s3_3", 10.3, () => this.playTone(587.33, 0.16, 0.035, "sine")],
      ["s3_4", 10.75, () => this.playTone(659.25, 0.25, 0.04, "sine")],

      // Scene 4: Contradiction catch alert + resolution
      ["s4_pill", 15.8, () => this.playChord([293.66, 440.0, 523.25], 0.9, 0.03)],
      ["s4_hl", 17.6, () => this.playTone(587.33, 0.45, 0.032, "sine")],

      // Scene 5: Study Studio rapid montage beats
      ["s5_quiz", 20.8, () => this.playTone(523.25, 0.22, 0.04, "triangle")],
      ["s5_card", 22.3, () => this.playTone(659.25, 0.28, 0.038, "sine")],
      ["s5_write", 23.8, () => this.playChord([329.63, 493.88, 659.25], 0.9, 0.028)],

      // Scene 6: Apple Keynote finale warm resolving chord
      ["s6_end", 26.2, () => this.playChord([196.0, 293.66, 392.0, 493.88, 587.33], 3.2, 0.024)],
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
