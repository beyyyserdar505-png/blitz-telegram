"use strict";
// The glowing core. It only draws: at most 30 frames a second, a few arcs on one canvas, nothing while the page is hidden,
// so that the main thread stays free for the sound.
const core = {
  mode: "", read: () => ["", 0], on: false, last: 0, turn: 0, level: 0, heat: 0, tint: [70, 190, 255],
  // colour, speed of the rings
  looks: { "": [[60, 130, 170], 0.15], wait: [[120, 150, 170], 1.2], on: [[70, 200, 255], 0.35], think: [[150, 130, 255], 2.4], speak: [[255, 170, 70], 0.7] },
  still: matchMedia("(prefers-reduced-motion: reduce)"),
  run(on) { const was = core.on; core.on = on; if (on && !was) requestAnimationFrame(core.frame); },
  frame(now) {
    if (!core.on) return;
    requestAnimationFrame(core.frame);
    if (now - core.last < 32) return;
    const dt = Math.min(0.1, (now - core.last) / 1000); core.last = now; core.draw(dt);
  },
  draw(dt) {
    const cv = document.getElementById("core"), box = cv.clientWidth, dpr = Math.min(2, devicePixelRatio || 1), size = Math.round(box * dpr);
    if (!size) return;
    if (cv.width !== size) cv.width = cv.height = size;
    const [mode, level] = core.read(), [tint, speed] = core.looks[mode], g = cv.getContext("2d");
    core.level += (level - core.level) * (level > core.level ? 0.6 : 0.18);
    core.tint = core.tint.map((v, i) => v + (tint[i] - v) * 0.12);
    if (!core.still.matches) core.turn += dt * speed;
    const t = core.turn, v = core.level, rgb = core.tint.map(Math.round).join(), ink = a => `rgba(${rgb},${a})`, TAU = Math.PI * 2;
    g.setTransform(size / 2, 0, 0, size / 2, size / 2, size / 2); g.clearRect(-1, -1, 2, 2); g.lineCap = "butt";
    const ring = (r, w, a, from, to) => { g.beginPath(); g.arc(0, 0, r, from, to); g.lineWidth = w; g.strokeStyle = ink(a); g.stroke(); };
    // glow
    const glow = g.createRadialGradient(0, 0, 0.05, 0, 0, 0.98); glow.addColorStop(0, ink(0.34 + v * 0.4)); glow.addColorStop(0.45, ink(0.1 + v * 0.16)); glow.addColorStop(1, ink(0));
    g.fillStyle = glow; g.fillRect(-1, -1, 2, 2);
    // outer scale: 60 marks that rise with the voice
    g.beginPath();
    for (let i = 0; i < 60; i++) {
      const a = i / 60 * TAU + t * 0.12, h = 0.025 + v * 0.11 * (0.5 + 0.5 * Math.sin(i * 2.4 + t * 9)), x = Math.cos(a), y = Math.sin(a);
      g.moveTo(x * 0.8, y * 0.8); g.lineTo(x * (0.8 + h), y * (0.8 + h));
    }
    g.lineWidth = 0.012; g.strokeStyle = ink(0.75); g.stroke();
    // broken rings that turn against each other
    for (let i = 0; i < 3; i++) ring(0.7, 0.03, 0.55, t + i * TAU / 3, t + i * TAU / 3 + 1.35);
    ring(0.61, 0.006, 0.5, 0, TAU);
    for (let i = 0; i < 2; i++) ring(0.53, 0.055, 0.3, -t * 1.6 + i * Math.PI, -t * 1.6 + i * Math.PI + 0.9);
    // the wave
    g.beginPath();
    for (let i = 0; i <= 72; i++) {
      const a = i / 72 * TAU, r = 0.4 + v * 0.055 * Math.sin(a * 6 + t * 7) + (0.006 + v * 0.03) * Math.sin(a * 11 - t * 5);
      i ? g.lineTo(Math.cos(a) * r, Math.sin(a) * r) : g.moveTo(Math.cos(a) * r, Math.sin(a) * r);
    }
    g.closePath(); g.lineWidth = 0.014; g.strokeStyle = ink(0.95); g.stroke();
    // the heart
    const r = 0.2 + v * 0.1 + 0.008 * Math.sin(t * 4), heart = g.createRadialGradient(0, 0, 0, 0, 0, r);
    heart.addColorStop(0, "rgba(255,255,255,.96)"); heart.addColorStop(0.45, ink(0.9)); heart.addColorStop(1, ink(0));
    g.fillStyle = heart; g.beginPath(); g.arc(0, 0, r, 0, TAU); g.fill();
  },
};
