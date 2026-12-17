// The report on the selected lake: how full it usually is, its driest and fullest month, what
// happened when, and how all of it was measured.
import { hectares, monthLabel, monthNote, period, title, trend } from "./changeTypes.js";
import WikipediaBox from "./WikipediaBox.jsx";

// The story's sentences (pipeline/story.py) that belong elsewhere in the report: these are
// already shown as figures and pictures, and the others are about the method.
const SHOWN_ABOVE = /^(Full size|Lowest water seen|Typical month):/;
const PHOTO_NOT_USED = /^The photo of /;

// Two bars: the typical month of each period, against the lake's full size.
function Levels({ lake: { figures, before, after } }) {
  const rows = [[period(before), figures.before_ha], [period(after), figures.after_ha]];
  return (
    <figure className="levels">
      <dl>
        {rows.map(([years, ha]) => (
          <div key={years}>
            <dt>{years}</dt>
            <dd>{ha === null ? "not known" : hectares(ha)}</dd>
            <dd className="level" aria-hidden="true">
              <div style={{ transform: `scaleX(${Math.min(1, (ha ?? 0) / figures.full_ha)})` }} />
            </dd>
          </div>
        ))}
      </dl>
      <figcaption className="note">
        Water in a typical month. A full bar is the lake at full size, about {hectares(figures.full_ha)}.
      </figcaption>
    </figure>
  );
}

// One month as a picture that takes the map to it (just the facts if it has no picture).
function Shot({ label, row, month, onMonth, frameUrl }) {
  const facts = (
    <>
      {row.frame && <img src={frameUrl(row.month)} alt="" width="170" height="170" loading="lazy" />}
      <span className="shot-line"><b>{label}</b><span>{hectares(row.water_ha)}</span></span>
      <span className="note">{monthLabel(row.month)}</span>
    </>
  );
  if (!row.frame) return <div className="shot">{facts}</div>;
  return (
    <button type="button" className="shot" aria-pressed={row.month === month} onClick={() => onMonth(row.month)}>
      {facts}
    </button>
  );
}

// How well radar did here, in words: tested against the clear photos, or why it isn't used.
function RadarNote({ radar }) {
  if (!radar) return null;
  const error = `${Math.round(radar.error * 100)}% of full size`;
  const worst = `${Math.round(radar.worst_error * 100)}%`;
  return (
    <p>
      {radar.used
        ? `Radar was checked against ${radar.tested_months} clear photos here: typically ${error} apart, ${worst} in the worst month.`
        : radar.tested_months
          ? `Radar is not used for this lake: checked against ${radar.tested_months} clear photos, it was typically off by ${error}.`
          : "Radar is not used for this lake: too few clear photos to check it against."}
    </p>
  );
}

export default function LakeDetails({ lake, month, onMonth, frameUrl }) {
  const { figures, story } = lake; // no figures = too few clear months, or almost no water
  // Only clear photos name the driest and fullest month: radar is off by a few percent.
  const photos = lake.timeline.filter((r) => r.source === "photo").sort((a, b) => a.water_ha - b.water_ha);
  const change = figures && trend(figures);
  const events = figures ? story.slice(0, -1).filter((line) => !SHOWN_ABOVE.test(line) && !PHOTO_NOT_USED.test(line)) : [];
  return (
    <article className="report">
      <header>
        <h2>{title(lake.lake)}</h2>
        {change && (
          <p className="lead">
            {change} in a typical month of {period(lake.after)} {change.startsWith("About") ? "as" : "than"} in {period(lake.before)}.
          </p>
        )}
        {figures ? <Levels lake={lake} /> : story.map((line) => <p key={line}>{line}</p>)}
      </header>

      {figures && (
        <section>
          <h3>Driest and fullest</h3>
          <div className="shots">
            <Shot label="Driest" row={photos[0]} {...{ month, onMonth, frameUrl }} />
            <Shot label="Fullest" row={photos.at(-1)} {...{ month, onMonth, frameUrl }} />
          </div>
        </section>
      )}

      {events.length > 0 && (
        <section>
          <h3>What happened</h3>
          {/* Written by fixed rules from the measured months (pipeline/story.py). */}
          <ul className="events">{events.map((line) => <li key={line}>{line}</li>)}</ul>
        </section>
      )}

      <WikipediaBox lake={lake.lake} />

      <section className="method">
        <h3>How it was measured</h3>
        {figures && <p>{story.at(-1)}</p>}
        {story.filter((line) => PHOTO_NOT_USED.test(line)).map((line) => <p key={line}>{line}</p>)}
        <RadarNote radar={lake.radar} />
        <p>
          Shows detected change only. It does not say why water changed (rain, drought,
          construction) or whether anything is legal. Water hidden under floating plants (e.g.
          water hyacinth) looks like land to these satellites.
        </p>
        <p>
          <a href={`/lakes/${lake.lake}/map.png`} target="_blank" rel="noreferrer">Open the water-frequency figure</a>
        </p>
        {lake.timeline.length > 0 && (
          <details>
            <summary>Every month as a table</summary>
            <table className="numbers">
              <tbody>
                {lake.timeline.map((r) => (
                  <tr key={r.month}><th scope="row">{monthLabel(r.month)}</th><td>{monthNote(r)}</td></tr>
                ))}
              </tbody>
            </table>
          </details>
        )}
      </section>
    </article>
  );
}
