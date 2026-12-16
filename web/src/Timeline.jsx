// The time bar under the map: one bar per month (hectares of water), which is also the
// control that moves the map through time.
//   solid bar   measured in a clear photo        hollow bar  measured by radar, through cloud
//   grey tick   not known: hidden by cloud, so "no data" never looks like "no water"
// Dragging and the arrow keys work because an invisible <input type="range"> lies on top of
// the bars: the browser's own slider does the work, and screen readers understand it.
import { useEffect, useRef, useState } from "react";
import { hectares, monthLabel, monthNote, title } from "./changeTypes.js";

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
  const shown = hover === null ? null : rows[hover];
  return (
    <section className="timeline" aria-label={`Water in ${title(lake.lake)}, month by month`}>
      {hasFrames && (
        <button type="button" className="play" onClick={play}
                aria-label={playing ? "Pause" : "Play through the months"}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            {playing ? <path d="M7 5h4v14H7zM13 5h4v14h-4z" /> : <path d="M8 5l11 7-11 7z" />}
          </svg>
        </button>
      )}
      <div className="axis" aria-hidden="true">
        <span>{hectares(top)}</span><span>0</span>
      </div>
      <div className="plot" style={{ "--n": rows.length }}>
        <div className="bars" ref={bars} onMouseMove={point} onMouseLeave={() => setHover(null)}>
          <input type="range" min="0" max={rows.length - 1} value={Math.max(at, 0)}
                 aria-label="Month shown on the map"
                 aria-valuetext={at < 0 ? "Change map" : `${monthLabel(month)}, ${monthNote(rows[at])}`}
                 onPointerDown={(e) => { // a first click on January 2019 is not a "change" from 0
                   setPlaying(false);
                   const box = e.currentTarget.getBoundingClientRect();
                   const i = Math.floor(((e.clientX - box.left) / box.width) * rows.length);
                   onMonth(rows[Math.max(0, Math.min(rows.length - 1, i))].month);
                 }}
                 onChange={(e) => { setPlaying(false); onMonth(rows[e.target.value].month); }} />
          <div className="bar-row" aria-hidden="true">
            {rows.map((r, i) => (
              <div key={r.month} className={
                `slot${i === at ? " now" : ""}${i === hover ? " hover" : ""}` +
                `${i && r.month.endsWith("-01") ? " new-year" : ""}`}>
                {/* At least 2px tall, so a nearly dry month still shows as a sliver. */}
                <div className={`bar ${r.source ?? "unknown"}`}
                     style={r.source ? { height: `max(2px, ${(100 * Math.min(r.water_ha, top)) / top}%)` } : undefined} />
              </div>
            ))}
          </div>
          {shown && (
            <div className="chart-tip" style={{ left: `clamp(80px, ${((hover + 0.5) / rows.length) * 100}%, calc(100% - 80px))` }}>
              <b>{monthLabel(shown.month)}</b> {monthNote(shown)}
            </div>
          )}
        </div>
        <div className="years" aria-hidden="true">{years.map((y) => <span key={y}>{y}</span>)}</div>
      </div>
      <ul className="timeline-key">
        <li><i className="bar photo" /> Clear photo</li>
        {usesRadar && <li><i className="bar radar" /> Radar, through cloud</li>}
        {rows.some((r) => !r.source) && <li><i className="bar unknown" /> Not known</li>}
      </ul>
    </section>
  );
}
