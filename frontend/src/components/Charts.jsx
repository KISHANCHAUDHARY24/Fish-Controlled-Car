import { useEffect, useRef } from "react";

export const DIR_ANGLE = {
  Right: 0, "Down-Right": 45, Down: 90, "Down-Left": 135,
  Left: 180, "Up-Left": 225, Up: 270, "Up-Right": 315,
};

export function DirectionArrow({ direction, size = 28 }) {
  if (direction === "Stationary" || !(direction in DIR_ANGLE)) {
    return <span className="arrow still" style={{ fontSize: size * 0.6 }}>●</span>;
  }
  return (
    <svg width={size} height={size} viewBox="-12 -12 24 24" className="arrow"
         style={{ transform: `rotate(${DIR_ANGLE[direction]}deg)` }} aria-label={direction}>
      <path d="M-9 0 H6 M1 -6 L8 0 L1 6" fill="none" stroke="currentColor" strokeWidth="2.6"
            strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Simple responsive line chart. series = [{ key, label, color }] over data rows with field `t` (epoch s). */
export function LineChart({ data, series, height = 160, unit = "" }) {
  const W = 600, H = height, P = { l: 36, r: 10, t: 10, b: 22 };
  if (!data || data.length < 2) return <div className="empty" style={{ height }}>Waiting for data…</div>;
  const t0 = data[0].t, t1 = data[data.length - 1].t || t0 + 1;
  const max = Math.max(1, ...data.flatMap((d) => series.map((s) => d[s.key] || 0))) * 1.15;
  const x = (t) => P.l + ((t - t0) / (t1 - t0 || 1)) * (W - P.l - P.r);
  const y = (v) => H - P.b - (v / max) * (H - P.t - P.b);
  const ticks = [0, max / 2, max];
  const fmt = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" preserveAspectRatio="none" style={{ height }}>
        {ticks.map((v, i) => (
          <g key={i}>
            <line x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} className="grid" />
            <text x={P.l - 6} y={y(v) + 4} textAnchor="end" className="axis">{v.toFixed(v < 10 ? 1 : 0)}</text>
          </g>
        ))}
        <text x={P.l} y={H - 4} className="axis">{fmt(t0)}</text>
        <text x={W - P.r} y={H - 4} textAnchor="end" className="axis">{fmt(t1)}</text>
        {series.map((s) => {
          const pts = data.map((d) => `${x(d.t)},${y(d[s.key] || 0)}`).join(" ");
          return (
            <g key={s.key}>
              <polygon points={`${x(t0)},${y(0)} ${pts} ${x(t1)},${y(0)}`} fill={s.color} opacity="0.12" />
              <polyline points={pts} fill="none" stroke={s.color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
            </g>
          );
        })}
      </svg>
      <div className="legend">
        {series.map((s) => (
          <span key={s.key}><i style={{ background: s.color }} />{s.label}{unit && ` (${unit})`}</span>
        ))}
      </div>
    </div>
  );
}

/** Rose chart showing how often fish swam in each direction. */
export function Compass({ counts }) {
  if (!counts) return <div className="empty">Waiting for data…</div>;
  const dirs = Object.keys(DIR_ANGLE);
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  const moving = dirs.reduce((a, d) => a + (counts[d] || 0), 0);
  const max = Math.max(1, ...dirs.map((d) => counts[d] || 0));
  const R = 80;
  return (
    <div className="compass">
      <svg viewBox="-115 -115 230 230">
        {[0.33, 0.66, 1].map((r) => <circle key={r} r={R * r} className="ring" />)}
        {dirs.map((d) => {
          const a = (DIR_ANGLE[d] * Math.PI) / 180;
          const len = ((counts[d] || 0) / max) * R;
          const half = (20 * Math.PI) / 180;
          const p1 = [Math.cos(a - half) * len, Math.sin(a - half) * len];
          const p2 = [Math.cos(a + half) * len, Math.sin(a + half) * len];
          const lx = Math.cos(a) * (R + 20), ly = Math.sin(a) * (R + 20);
          const pct = moving ? Math.round(((counts[d] || 0) / moving) * 100) : 0;
          return (
            <g key={d}>
              <path d={`M0 0 L${p1[0]} ${p1[1]} A${len} ${len} 0 0 1 ${p2[0]} ${p2[1]} Z`} className="wedge" />
              <text x={lx} y={ly + 4} textAnchor="middle" className="axis">{d.replace("-", "")}</text>
              <title>{`${d}: ${counts[d] || 0} (${pct}% of movement)`}</title>
            </g>
          );
        })}
      </svg>
      <p className="muted">
        Stationary: {total ? Math.round(((counts.Stationary || 0) / total) * 100) : 0}% of samples
      </p>
    </div>
  );
}

/** Heatmap of where fish spend their time. */
export function Heatmap({ data }) {
  const ref = useRef();
  useEffect(() => {
    const c = ref.current;
    if (!c || !data) return;
    const { grid, cols, rows } = data;
    const ctx = c.getContext("2d");
    const cw = c.width / cols, ch = c.height / rows;
    const max = Math.max(1, ...grid.flat());
    ctx.fillStyle = "#0b1d2a";
    ctx.fillRect(0, 0, c.width, c.height);
    grid.forEach((row, y) =>
      row.forEach((v, x) => {
        if (!v) return;
        const k = Math.sqrt(v / max);
        ctx.fillStyle = `hsla(${200 - k * 160}, 90%, ${35 + k * 25}%, ${0.25 + k * 0.75})`;
        ctx.fillRect(x * cw, y * ch, cw + 0.5, ch + 0.5);
      }),
    );
  }, [data]);
  return (
    <div>
      <canvas ref={ref} width={320} height={240} className="heatmap" />
      <div className="legend"><span>Rarely visited</span><span className="scale" /><span>Most time</span></div>
    </div>
  );
}

/** Top-view map of current fish positions with movement trails. */
export function TankMap({ latest, trails }) {
  const ref = useRef();
  const w = latest?.frame_w || 640, h = latest?.frame_h || 480;
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.strokeStyle = "rgba(120,200,255,0.08)";
    for (let i = 1; i < 8; i++) {
      ctx.beginPath(); ctx.moveTo((w / 8) * i, 0); ctx.lineTo((w / 8) * i, h); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, (h / 6) * i); ctx.lineTo(w, (h / 6) * i); ctx.stroke();
    }
    for (const f of latest?.fish || []) {
      const color = fishColor(f.id);
      const trail = trails[f.id] || [];
      trail.forEach(([x, y], i) => {
        if (!i) return;
        const [px, py] = trail[i - 1];
        ctx.strokeStyle = color;
        ctx.globalAlpha = i / trail.length;
        ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(x, y); ctx.stroke();
      });
      ctx.globalAlpha = 1;
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(f.x, f.y, 9, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#fff";
      ctx.font = "bold 15px system-ui";
      ctx.fillText(`#${f.id}`, f.x + 12, f.y - 10);
    }
  }, [latest, trails, w, h]);
  return (
    <div className="tankmap">
      <canvas ref={ref} width={w} height={h} />
      <span className="edge top">Back glass (Up)</span>
      <span className="edge bottom">Front glass (Down)</span>
    </div>
  );
}

export function fishColor(id) {
  const hue = (id * 67) % 360;
  return `hsl(${hue}, 80%, 60%)`;
}
