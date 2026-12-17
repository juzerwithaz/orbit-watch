// "Add a lake": draw a box, name it, pick the two periods, send it as a job, then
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

// The job being followed is remembered in the browser, so reloading the page during a
// 2-hour job keeps showing it (and its timer) instead of forgetting it.
const SAVED_JOB = "orbitwatch.job";

// Seconds -> "4:07" or "1:04:07", like a stopwatch.
function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(sec)}` : `${m}:${two(sec)}`;
}

// Seconds -> "1 h 52 min" / "38 min" / "45 s", for a finished job.
function duration(seconds) {
  const m = Math.round(seconds / 60);
  if (seconds < 60) return `${Math.round(seconds)} s`;
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`;
}

// The server's times are UTC text like "2026-12-11T06:26:12+00:00"; Date understands them.
const secondsBetween = (from, to) => (Date.parse(to) - Date.parse(from)) / 1000;

function YearRange({ label, value, onChange }) {
  const [from, to] = value;
  return (
    <div className="year-range">
      <span>{label}</span>
      <select aria-label={`${label}, first year`} value={from} onChange={(e) => onChange([Number(e.target.value), Math.max(to, Number(e.target.value))])}>
        {YEARS.map((y) => <option key={y}>{y}</option>)}
      </select>
      <span>to</span>
      <select aria-label={`${label}, last year`} value={to} onChange={(e) => onChange([Math.min(from, Number(e.target.value)), Number(e.target.value)])}>
        {YEARS.map((y) => <option key={y}>{y}</option>)}
      </select>
    </div>
  );
}

export default function RequestForm({ box, drawing, onDraw, onCancelDraw, onClearBox, onJobDone,
                                     suggestedName, open, onOpen, onClose }) {
  const [name, setName] = useState("");
  const [before, setBefore] = useState([2019, 2020]);
  const [after, setAfter] = useState([2023, 2024]);
  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);

  // On page load: pick up the job we were following before the reload, if any.
  useEffect(() => {
    const id = localStorage.getItem(SAVED_JOB);
    if (id) getJob(id).then(setJob).catch(() => localStorage.removeItem(SAVED_JOB));
  }, []);

  const area = box ? areaKm2(box) : null;
  const running = job && (job.status === "queued" || job.status === "running");

  // A place was picked in the search: fill in its name (you can still change it).
  useEffect(() => {
    if (suggestedName && !running) setName(suggestedName.name);
  }, [suggestedName]);
  // After a reload, a job that is still running shows itself again.
  useEffect(() => {
    if (running) onOpen();
  }, [running]);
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
      const created = await postJob({ name, bbox: box, before: range(...before), after: range(...after) });
      setJob(created);
      localStorage.setItem(SAVED_JOB, created.id);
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
    // Hidden, not removed, while the report shows: it keeps following its job.
    <section className="request" hidden={!open}>
      <button type="button" className="text-button" onClick={onClose}>Back to the report</button>
      <h2>Add a lake</h2>
      <p className="lead">OrbitWatch measures its water month by month and compares two periods.</p>
      <form onSubmit={submit}>
        <ol className="steps">
          <li>
            <h3>Mark the lake on the map</h3>
            <p className="note">
              {drawing ? "Click one corner on the map, then the opposite corner."
                : box ? `Your box covers ${area.toFixed(1)} km².`
                : "Find it with the search at the top, or draw a box around it yourself."}
            </p>
            <div className="row">
              {drawing
                ? <button type="button" onClick={onCancelDraw}>Cancel drawing</button>
                : <button type="button" onClick={onDraw} disabled={running}>{box ? "Redraw box" : "Draw a box"}</button>}
              {box && !drawing && <button type="button" className="text-button" onClick={onClearBox}>Clear box</button>}
            </div>
          </li>
          <li>
            <h3><label htmlFor="lake-name">Name it</label></h3>
            <input id="lake-name" name="name" type="text" autoComplete="off" value={name}
                   placeholder="hussain_sagar" disabled={running}
                   onChange={(e) => setName(e.target.value.toLowerCase())} />
          </li>
          <li>
            <h3>Choose the two periods</h3>
            <YearRange label="Before" value={before} onChange={setBefore} />
            <YearRange label="After" value={after} onChange={setAfter} />
          </li>
        </ol>
        <button type="submit" className="primary" disabled={Boolean(problem) || running}>Add this lake</button>
        {problem && box && <p className="note">{problem}</p>}
      </form>

      {error && <p className="error" role="alert">{error}</p>}
      {job && <JobStatus job={job} />}
    </section>
  );
}

function JobStatus({ job }) {
  const live = job.status === "queued" || job.status === "running";
  // Tick once a second while the job is live, so the timer moves between status checks.
  const [now, setNow] = useState(() => new Date().toISOString());
  useEffect(() => {
    if (!live) return;
    const tick = setInterval(() => setNow(new Date().toISOString()), 1000);
    return () => clearInterval(tick);
  }, [live]);

  const timer =
    job.status === "queued" ? `waiting ${clock(secondsBetween(job.created_at, now))}` :
    job.status === "running" && job.started_at ? clock(secondsBetween(job.started_at, now)) :
    job.started_at && job.finished_at ? `took ${duration(secondsBetween(job.started_at, job.finished_at))}` :
    null;

  const text = {
    queued: "Waiting for the worker.",
    running: `Working: ${job.stage ?? "starting"}.`,
    done: "Done. The lake is now in the list.",
    failed: `Failed: ${job.error}`,
  }[job.status];
  return (
    <p className={`status ${job.status}`}>
      <strong>Job {job.id}</strong> {text}
      {timer && <span className="timer">{timer}</span>}
      {job.status === "running" && (
        <span className="note"> Small lakes take about an hour, big boxes several hours. You can close this page: the job keeps going.</span>
      )}
    </p>
  );
}
