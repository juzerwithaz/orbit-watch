// "Watch a new lake": draw a box, name it, pick the two periods, send it as a job, then
// follow the job until it's done. The server re-checks everything (size, name, years);
// the checks here only give quicker feedback.

import { useEffect, useState } from "react";
import { getJob, postJob } from "./api.js";

const FIRST_YEAR = 2019; // the processed Sentinel-2 archive is complete from here
const YEARS = Array.from({ length: new Date().getFullYear() - FIRST_YEAR + 1 }, (_, i) => FIRST_YEAR + i);
const MAX_KM2 = 400; // same limit as [process] max_area_km2 on the server

// Same formula as box_area_km2 in pipeline/process_lake.py.
function areaKm2([w, s, e, n]) {
  const midLat = (((s + n) / 2) * Math.PI) / 180;
  return (e - w) * 111.32 * Math.cos(midLat) * (n - s) * 111.32;
}

const range = (from, to) => YEARS.filter((y) => y >= from && y <= to).map(String);

function YearRange({ label, value, onChange }) {
  const [from, to] = value;
  return (
    <div className="year-range">
      <span>{label}</span>
      <select value={from} onChange={(e) => onChange([Number(e.target.value), Math.max(to, Number(e.target.value))])}>
        {YEARS.map((y) => <option key={y}>{y}</option>)}
      </select>
      <span>to</span>
      <select value={to} onChange={(e) => onChange([Math.min(from, Number(e.target.value)), Number(e.target.value)])}>
        {YEARS.map((y) => <option key={y}>{y}</option>)}
      </select>
    </div>
  );
}

export default function RequestForm({ box, drawing, onDraw, onCancelDraw, onClearBox, onJobDone,
                                     suggestedName }) {
  const [name, setName] = useState("");
  const [before, setBefore] = useState([2019, 2020]);
  const [after, setAfter] = useState([2023, 2024]);
  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);

  const area = box ? areaKm2(box) : null;
  const running = job && (job.status === "queued" || job.status === "running");

  // A place was picked in the search: fill in its name (you can still change it).
  useEffect(() => {
    if (suggestedName && !running) setName(suggestedName.name);
  }, [suggestedName]);
  const problem =
    !box ? "Draw a box around the lake first." :
    area > MAX_KM2 ? `The box is ${area.toFixed(0)} km², the limit is ${MAX_KM2} km².` :
    !/^[a-z0-9_]{2,40}$/.test(name) ? "Name: 2–40 lowercase letters, digits or _." :
    before[1] >= after[0] ? "The 'before' years must all come before the 'after' years." :
    null;

  async function submit(e) {
    e.preventDefault(); // a form would otherwise reload the page
    setError(null);
    try {
      setJob(await postJob({ name, bbox: box, before: range(...before), after: range(...after) }));
    } catch (err) {
      setError(err.message);
    }
  }

  // While a job is queued or running, ask the server for its status every 3 seconds.
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(async () => {
      try {
        const latest = await getJob(job.id);
        setJob(latest);
        if (latest.status === "done") onJobDone(latest.name);
      } catch (err) {
        setError(err.message);
      }
    }, 3000);
    return () => clearInterval(timer); // job finished (or form closed): stop asking
  }, [running, job?.id]);

  return (
    <section>
      <h2>Watch a new lake</h2>
      <div className="row">
        {drawing ? (
          <button type="button" onClick={onCancelDraw}>Cancel drawing</button>
        ) : (
          <button type="button" onClick={onDraw} disabled={running}>
            {box ? "Redraw box" : "Draw a box"}
          </button>
        )}
        {box && !drawing && <button type="button" className="link" onClick={onClearBox}>Clear</button>}
      </div>
      {drawing && <p className="muted small">Click one corner on the map, then the opposite corner.</p>}
      {box && !drawing && <p className="muted small">Box: {area.toFixed(1)} km²</p>}

      <form onSubmit={submit}>
        <label>
          Name
          <input value={name} placeholder="e.g. bellandur" disabled={running}
                 onChange={(e) => setName(e.target.value.toLowerCase())} />
        </label>
        <YearRange label="Before" value={before} onChange={setBefore} />
        <YearRange label="After" value={after} onChange={setAfter} />
        <button type="submit" className="primary" disabled={Boolean(problem) || running}>
          Watch this lake
        </button>
        {problem && box && <p className="muted small">{problem}</p>}
      </form>

      {error && <p className="error">{error}</p>}
      {job && <JobStatus job={job} />}
    </section>
  );
}

function JobStatus({ job }) {
  const text = {
    queued: "Waiting for the worker…",
    running: `Working: ${job.stage ?? "starting"}…`,
    done: "Done. The lake is now in the list.",
    failed: `Failed: ${job.error}`,
  }[job.status];
  return (
    <p className={`status ${job.status}`}>
      <strong>Job {job.id}</strong> · {text}
      {job.status === "running" && (
        <span className="muted small"> A new lake takes about 30–60 minutes.</span>
      )}
    </p>
  );
}
