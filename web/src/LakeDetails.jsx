// The selected lake: its water over time (chart + story), its numbers (which double as the
// change legend), the layer switch, the frequency legend, and the opacity slider.
import { CHANGE_TYPES, LAYERS, hectares, period } from "./changeTypes.js";
import WaterChart from "./WaterChart.jsx";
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

export default function LakeDetails({ lake, layer, onLayer, opacity, onOpacity }) {
  const months = (p) => lake.months_used[p].length;
  const label = (key) =>
    key === "water_before" ? `How often water, ${period(lake.before)}` :
    key === "water_after" ? `How often water, ${period(lake.after)}` : "Detected change";
  return (
    <section>
      <h2 className="lake-title">{lake.lake}</h2>
      <p className="muted small">
        {period(lake.before)} ({months("before")} clear months) vs{" "}
        {period(lake.after)} ({months("after")} clear months)
      </p>

      {lake.story.length > 0 && (
        <div className="history">
          <h3>Water over time</h3>
          <WaterChart lake={lake} />
          {/* Written by fixed rules from the measured months (pipeline/story.py). */}
          <ul className="story">
            {lake.story.map((line, i) => (
              <li key={i} className={i === lake.story.length - 1 ? "muted small" : ""}>{line}</li>
            ))}
          </ul>
        </div>
      )}
      <WikipediaBox lake={lake.lake} />

      <fieldset className="layers">
        <legend className="small">Map layer</legend>
        {LAYERS.map((l) => (
          <label key={l.key} className="radio">
            <input type="radio" name="layer" checked={layer === l.key} onChange={() => onLayer(l.key)} />
            {label(l.key)}
          </label>
        ))}
      </fieldset>

      {layer === "change" ? (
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
      ) : (
        <FrequencyLegend />
      )}

      <label className="slider">
        Layer opacity
        <input type="range" min="0" max="1" step="0.05" value={opacity}
               onChange={(e) => onOpacity(Number(e.target.value))} />
      </label>
      <p className="muted small">Click anywhere on the map to see that spot's numbers.</p>
      <p className="small">
        <a href={`/lakes/${lake.lake}/map.png`} target="_blank" rel="noreferrer">
          Water-frequency figure ↗
        </a>
      </p>
      <p className="muted small note">
        Shows detected change only. It does not say why water changed (rain, drought,
        construction) or whether anything is legal. Water hidden under floating plants (e.g.
        water hyacinth) looks like land to this satellite.
      </p>
    </section>
  );
}
