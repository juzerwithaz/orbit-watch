// The water profile along the bottom: how much water the lake had, month by month. It is also
// the control that moves the map through time.
//   the blue shape       hectares of water; it stops where nothing is known, so "no data"
//                        never looks like "no water"
//   the strip under it   how each month was measured: photo, radar through cloud, or not known
// Dragging and the arrow keys work because an invisible <input type="range"> lies on top:
// the browser's own slider does the work, and screen readers understand it.
import { useEffect, useRef, useState } from "react";
import { hectares, monthLabel, monthNote, period, title } from "./changeTypes.js";
import { knownRuns, surface } from "./waterPath.js";

const STEP_MS = 650; // time per month while playing

// A round number just above the biggest value: 1,234 -> 1,500, so the axis reads easily.
function niceMax(v) {
  const step = 10 ** Math.floor(Math.log10(v));
  return [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((f) => f * step).find((n) => n >= v);
}

export default function Timeline({ lake, month, onMonth, frameUrl }) {
  const [playing, setPlaying] = useState(false);
  const [hover, setHover] = useState(null); // index under the mouse
  const bars = useRef(null);
  const rows = lake.timeline;
  const at = rows.findIndex((r) => r.month === month); // -1 = the change map is showing
  const hasFrames = rows.some((r) => r.frame);
  const top = niceMax(Math.max(1, ...rows.map((r) => r.water_ha ?? 0)));
  const usesRadar = rows.some((r) => r.source === "radar");

  useEffect(() => setPlaying(false), [lake.lake]);

  // Playing: every STEP_MS go to the next month that has a picture; stop after the last one.
  useEffect(() => {
    if (!playing) return;
    const next = rows.findIndex((r, i) => i > at && r.frame);
    if (next < 0) return setPlaying(false);
    // Load the pictures after it already, so the map never waits for the network.
    rows.slice(next).filter((r) => r.frame).slice(0, 6)
      .forEach((r) => { new Image().src = frameUrl(r.month); });
    const timer = setTimeout(() => onMonth(rows[next].month), at < 0 ? 0 : STEP_MS);
    return () => clearTimeout(timer);
  }, [playing, at, lake]);

  function play() {
    if (playing) return setPlaying(false);
    if (!rows.some((r, i) => i > at && r.frame)) onMonth(rows.find((r) => r.frame).month); // again
    setPlaying(true);
  }

  // Which month lies under the mouse, for the small label above the bars.
  function point(e) {
    const box = bars.current.getBoundingClientRect();
    const i = Math.floor(((e.clientX - box.left) / box.width) * rows.length);
    setHover(Math.max(0, Math.min(rows.length - 1, i)));
  }

  const years = rows.filter((r) => r.month.endsWith("-01")).map((r) => r.month.slice(0, 4));
  const across = (i) => `${(100 * i) / rows.length}%`; // where month i starts along the chart
  const now = rows[at];
  // The two periods the change map compares, marked over the years they cover.
  const periods = [["Before", lake.before], ["After", lake.after]].map(([name, its]) => {
    const inside = rows.filter((r) => its.includes(r.month.slice(0, 4)));
    const style = { left: across(rows.indexOf(inside[0])), width: across(inside.length) };
    return { name, years: period(its), style };
  });
  return (
    <section className="timeline" aria-label={`Water in ${title(lake.lake)}, month by month`}>
      <div className="readout">
        {hasFrames && (
          <button type="button" className="play" onClick={play}
                  aria-label={playing ? "Pause" : "Play through the months"}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              {playing ? <path d="M7 5h4v14H7zM13 5h4v14h-4z" /> : <path d="M8 5l11 7-11 7z" />}
            </svg>
          </button>
        )}
        <div>
          <p className="readout-month">{now ? monthLabel(month) : `${years[0]} to ${years.at(-1)}`}</p>
          <p className="readout-ha">
            {!now ? `${rows.length} months` : !now.source ? "Not known"
              : `${now.source === "radar" ? "About " : ""}${hectares(now.water_ha)}`}
          </p>
          <p className="note">
            {!now ? (hasFrames ? "Press play, or pick a month" : "Pick a month on the chart")
              : now.source === "photo" ? "Clear photo, Sentinel-2"
              : now.source === "radar" ? "Radar, Sentinel-1" : "Hidden by cloud"}
          </p>
        </div>
      </div>

      <div className="axis" aria-hidden="true"><span>{hectares(top)}</span><span>0</span></div>
      <div className="plot">
        <div className="periods" aria-hidden="true">
          {periods.map((p) => <span key={p.name} style={p.style}>{p.name}<span>, {p.years}</span></span>)}
        </div>
        <div className="bars" ref={bars} style={{ "--n": rows.length }}
             onMouseMove={point} onMouseLeave={() => setHover(null)}>
          <input type="range" min="0" max={rows.length - 1} value={Math.max(at, 0)}
                 aria-label="Month shown on the map"
                 aria-valuetext={now ? `${monthLabel(month)}, ${monthNote(now)}` : "Change map"}
                 onPointerDown={(e) => { // a first click on January 2019 is not a "change" from 0
                   setPlaying(false);
                   const box = e.currentTarget.getBoundingClientRect();
                   const i = Math.floor(((e.clientX - box.left) / box.width) * rows.length);
                   onMonth(rows[Math.max(0, Math.min(rows.length - 1, i))].month);
                 }}
                 onChange={(e) => { setPlaying(false); onMonth(rows[e.target.value].month); }} />
          <div className="profile" aria-hidden="true">
            {periods.map((p) => <i key={p.name} className="band" style={p.style} />)}
            {years.map((y, i) => i > 0 && <i key={y} className="new-year" style={{ left: across(i * 12) }} />)}
            <svg viewBox={`0 0 ${rows.length} 100`} preserveAspectRatio="none">
              {knownRuns(rows).map((run) => {
                const line = surface(rows, run, top);
                return (
                  <g key={run[0]}>
                    <path className="water" d={`${line}V100H${run[0]}Z`} />
                    <path className="shore" d={line} />
                  </g>
                );
              })}
            </svg>
            {hover !== null && <i className="cursor" style={{ left: across(hover + 0.5) }} />}
            {now && <i className="cursor now" style={{ left: across(at + 0.5) }} />}
          </div>
          {hover !== null && (
            <div className="chart-tip" style={{ left: `clamp(130px, ${across(hover + 0.5)}, calc(100% - 130px))` }}>
              <b>{monthLabel(rows[hover].month)}</b> {monthNote(rows[hover])}
            </div>
          )}
        </div>
        <div className="sources" aria-hidden="true">
          {rows.map((r) => <i key={r.month} className={r.source ?? "unknown"} />)}
        </div>
        <div className="years" aria-hidden="true">{years.map((y) => <span key={y}>{y}</span>)}</div>
      </div>
      <ul className="timeline-key">
        <li><i className="photo" /> Clear photo</li>
        {usesRadar && <li><i className="radar" /> Radar, through cloud</li>}
        {rows.some((r) => !r.source) && <li><i className="unknown" /> Not known</li>}
      </ul>
    </section>
  );
}
