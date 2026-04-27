/**
 * Synthesized boot sound for the JARVIS welcome home sequence.
 * Uses Web Audio API — no external files needed.
 */
export function playBootSound(): void {
  let ctx: AudioContext;
  try {
    ctx = new AudioContext();
  } catch {
    return; // audio not available
  }

  const now = ctx.currentTime;

  // 1. Low hum: 80Hz sine, fade in then out
  const hum = ctx.createOscillator();
  const humGain = ctx.createGain();
  hum.type = "sine";
  hum.frequency.value = 80;
  humGain.gain.setValueAtTime(0, now);
  humGain.gain.linearRampToValueAtTime(0.25, now + 0.3);
  humGain.gain.linearRampToValueAtTime(0, now + 1.0);
  hum.connect(humGain);
  humGain.connect(ctx.destination);
  hum.start(now);
  hum.stop(now + 1.05);

  // 2. Rising sweep: 200Hz → 800Hz over 0.8s
  const sweep = ctx.createOscillator();
  const sweepGain = ctx.createGain();
  sweep.type = "sine";
  sweep.frequency.setValueAtTime(200, now + 0.1);
  sweep.frequency.linearRampToValueAtTime(800, now + 0.9);
  sweepGain.gain.setValueAtTime(0.15, now + 0.1);
  sweepGain.gain.linearRampToValueAtTime(0, now + 1.0);
  sweep.connect(sweepGain);
  sweepGain.connect(ctx.destination);
  sweep.start(now + 0.1);
  sweep.stop(now + 1.05);

  // 3. Three confirmation beeps: 1200Hz, 50ms each
  [0.9, 1.0, 1.1].forEach((offset) => {
    const beep = ctx.createOscillator();
    const beepGain = ctx.createGain();
    beep.type = "sine";
    beep.frequency.value = 1200;
    beepGain.gain.setValueAtTime(0.2, now + offset);
    beepGain.gain.linearRampToValueAtTime(0, now + offset + 0.05);
    beep.connect(beepGain);
    beepGain.connect(ctx.destination);
    beep.start(now + offset);
    beep.stop(now + offset + 0.06);
  });
}
