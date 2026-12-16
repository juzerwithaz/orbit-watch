// The selected lake: its story, the map layers with their legend, and background.
import { CHANGE_TYPES, LAYERS, hectares, monthLabel, monthNote, period, title } from "./changeTypes.js";
import WikipediaBox from "./WikipediaBox.jsx";

function FrequencyLegend() {
  // Same ramp as the map: matplotlib "Blues" from 30 % to 100 % of its range.
  return (
    <div className="freq-legend">
      <div className="ramp" />
      <div className="ramp-labels muted small">
        <span>10 % of months</span><span>50 %</span><span>always</span>
      </div>
      <p className="muted small">Clear = water in under 10 % of clear months, or never seen clearly.</p>
    </div>
  );
}

// How well radar did here, in words: tested against the clear photos, or why it isn't used.
function RadarNote({ radar }) {
  if (!radar) return null;
  const error = `${Math.round(radar.error * 100)} % of full size`;
  const worst = `${Math.round(radar.worst_error * 100)} %`;
  return (
    <p className="muted small">
      {radar.used
        ? `Radar was checked against ${radar.tested_months} clear photos here: typically ${error} apart, ${worst} in the worst month.`
        : radar.tested_months
          ? `Radar is not used for this lake: checked against ${radar.tested_months} clear photos, it was typically off by ${error}.`
          : "Radar is not used for this lake: too few clear photos to check it against."}
    </p>
  );
}

export default function LakeDetails({ lake, layer, onLayer, opacity, onOpacity }) {
  const label = {
    change: "What changed",
    water_before: `How often water, ${period(lake.before)}`,
    water_after: `How often water, ${period(lake.after)}`,
  };
  return (
    <section className="details">
      <h2 className="lake-title">{title(lake.lake)}</h2>

      {lake.story.length > 0 && (
        <>
          {/* Written by fixed rules from the measured months (pipeline/story.py). */}
          <ul className="story">
            {lake.story.slice(0, -1).map((line) => <li key={line}>{line}</li>)}
          </ul>
          <p className="muted small">{lake.story.at(-1)}</p>
          <RadarNote radar={lake.radar} />
          <details className="small">
            <summary>Every month as a table</summary>
            <table className="numbers">
              <tbody>
                {lake.timeline.map((r) => (
                  <tr key={r.month}><td>{monthLabel(r.month)}</td><td>{monthNote(r)}</td></tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}

      <fieldset className="layers">
        <legend>Compare {period(lake.before)} with {period(lake.after)}</legend>
        {LAYERS.map((key) => (
          <label key={key} className="radio">
            <input type="radio" name="layer" checked={layer === key} onChange={() => onLayer(key)} />
            {label[key]}
          </label>
        ))}
      </fieldset>

      {layer === "water_before" || layer === "water_after" ? <FrequencyLegend /> : (
        <table className="numbers">
          <tbody>
            {CHANGE_TYPES.map((t) => (
              <tr key={t.key}>
                {/* The coloured square carries the meaning; the text stays in normal ink. */}
                <td><span className="swatch" style={{ background: t.colour }} /></td>
                <td>
                  {t.key}
                  <div className="muted small">{t.note}</div>
                </td>
                <td className="num">{hectares(lake.hectares[t.key] ?? 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {layer && (  // no layer = the map shows one month's picture, always at full strength
        <label className="slider">
          Layer opacity
          <input type="range" min="0" max="1" step="0.05" value={opacity}
                 onChange={(e) => onOpacity(Number(e.target.value))} />
        </label>
      )}
      <p className="muted small">
        Click anywhere on the map to see that spot's numbers, or open the{" "}
        <a href={`/lakes/${lake.lake}/map.png`} target="_blank" rel="noreferrer">water-frequency figure</a>.
      </p>

      <WikipediaBox lake={lake.lake} />
      <p className="muted small">
        Shows detected change only. It does not say why water changed (rain, drought,
        construction) or whether anything is legal. Water hidden under floating plants (e.g.
        water hyacinth) looks like land to these satellites.
      </p>
    </section>
  );
}
