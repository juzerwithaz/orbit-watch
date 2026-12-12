// The lake's water month by month: one bar per clearly seen month, the before and after
// periods side by side with a break between them (the years in between were not downloaded).
// A grey tick marks a month hidden by cloud, so "no data" never looks like "no water".
// Plain SVG: 48 bars don't need a chart library.
import { useState } from "react";
import { hectares } from "./changeTypes.js";

const W = 324, H = 132, LEFT = 36, RIGHT = 4, TOP = 8, BOTTOM = 22, BREAK = 16;
const BASE = H - BOTTOM;  // y of the zero line
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const monthLabel = (m) => `${MONTHS[Number(m.slice(5)) - 1]} ${m.slice(0, 4)}`;

// A round number just above the biggest value: 1,234 -> 1,500, so the axis reads easily.
function niceMax(v) {
  const step = 10 ** Math.floor(Math.log10(v));
  return [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((f) => f * step).find((n) => n >= v);
}

// A bar with rounded top corners, square on the zero line.
function barPath(x, y, w) {
  const r = Math.min(1.5, (BASE - y) / 2, w / 2);
  return `M${x},${BASE}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}` +
         `Q${x + w},${y} ${x + w},${y + r}V${BASE}Z`;
}

function slotsFor(lake) {
  // One slot per calendar month of each period, in order; a period starts after a break.
  const byMonth = new Map(lake.monthly.map((r) => [r.month, r]));
  const n = 12 * (lake.before.length + lake.after.length);
  const width = (W - LEFT - RIGHT - BREAK) / n;
  const slots = [], years = [];
  let i = 0;
  [lake.before, lake.after].forEach((period, p) => {
    for (const year of period) {
      years.push({ year, x: LEFT + p * BREAK + (i + 6) * width });
      for (let m = 1; m <= 12; m++, i++) {
        const month = `${year}-${String(m).padStart(2, "0")}`;
        slots.push({ month, x: LEFT + p * BREAK + i * width, row: byMonth.get(month) });
      }
    }
  });
  return { slots, years, width, breakX: LEFT + 12 * lake.before.length * width };
}

export default function WaterChart({ lake }) {
  const [hover, setHover] = useState(null);
  const { slots, years, width, breakX } = slotsFor(lake);
  const clear = lake.monthly.filter((r) => r.clear);
  const top = niceMax(Math.max(1, ...clear.map((r) => r.water_ha)));
  const y = (v) => BASE - (BASE - TOP) * Math.min(v, top) / top;
  const tip = (s) => !s.row ? "too cloudy, skipped"
    : s.row.clear ? hectares(s.row.water_ha) : "partly hidden by cloud";

  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img"
           aria-label="Water area in each clearly seen month">
        {[0, top / 2, top].map((v) => (
          <g key={v}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(v)} y2={y(v)} className="grid" />
            <text x={LEFT - 5} y={y(v) + 3.5} className="axis" textAnchor="end">
              {v.toLocaleString("en")}
            </text>
          </g>
        ))}
        {slots.map((s) => {
          const w = width - 1.5, x = s.x + 0.75;
          if (s.row?.clear) {
            // At least 1.5 px tall, so a nearly dry month still shows as a sliver of blue.
            const yy = Math.min(y(s.row.water_ha), BASE - (s.row.water_ha > 0 ? 1.5 : 0));
            return <path key={s.month} d={barPath(x, yy, w)} className="bar" />;
          }
          return <rect key={s.month} x={x} y={BASE - 3} width={w} height={3} className="hidden-month" />;
        })}
        {hover && <rect x={hover.x} y={TOP} width={width} height={BASE - TOP} className="hover-band" />}
        {/* The break: two slanted strokes on the zero line. */}
        <path d={`M${breakX + 5},${BASE + 3}l3,-6M${breakX + 9},${BASE + 3}l3,-6`} className="break" />
        {years.map((yr) => (
          <text key={yr.year} x={yr.x} y={H - 6} className="axis" textAnchor="middle">{yr.year}</text>
        ))}
        {/* Hover targets: the full height of each month, wider than its thin bar. */}
        {slots.map((s) => (
          <rect key={s.month} x={s.x} y={TOP} width={width} height={BASE - TOP + 4}
                fill="transparent" onMouseEnter={() => setHover(s)} onMouseLeave={() => setHover(null)} />
        ))}
      </svg>
      {hover && (
        <div className="chart-tip" style={{ left: `${((hover.x + width / 2) / W) * 100}%` }}>
          <b>{monthLabel(hover.month)}</b> {tip(hover)}
        </div>
      )}
      <p className="muted small chart-key">
        Hectares of water in each clear month. Grey ticks: months hidden by cloud.
        The // break: years in between not measured.
      </p>
      <details className="small">
        <summary>Numbers as a table</summary>
        <table className="numbers">
          <tbody>
            {slots.map((s) => (
              <tr key={s.month}>
                <td>{monthLabel(s.month)}</td>
                <td className="num">{tip(s)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
