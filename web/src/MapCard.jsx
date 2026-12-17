// The card on the map: which picture is showing, and what its colours mean.
import { CHANGE_TYPES, LAYERS, hectares, monthLabel, period } from "./changeTypes.js";

// Same colours as the map: matplotlib "Blues" from 30 % to 100 % of its range.
function FrequencyLegend() {
  return (
    <div>
      <div className="ramp" />
      <div className="ramp-labels"><span>10% of months</span><span>50%</span><span>always</span></div>
      <p className="note">Clear: water in under 10% of clear months, or never seen clearly.</p>
    </div>
  );
}

function ChangeLegend({ lake }) {
  return (
    <table className="legend">
      <tbody>
        {CHANGE_TYPES.map((t) => (
          <tr key={t.key}>
            {/* The coloured square carries the meaning; the text stays in normal ink. */}
            <td><span className="swatch" style={{ background: t.colour }} /></td>
            <td>{t.key}<span className="note">{t.note}</span></td>
            <td className="num">{hectares(lake.hectares[t.key] ?? 0)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// month: the timeline row on the map, or undefined when the map shows `layer`.
export default function MapCard({ lake, layer, onLayer, month, opacity, onOpacity }) {
  const label = { change: "Change", water_before: period(lake.before), water_after: period(lake.after) };
  return (
    <section className="map-card" aria-label="Map layers">
      <fieldset className="segments">
        <legend>Compare two periods</legend>
        {LAYERS.map((key) => (
          <label key={key}>
            <input type="radio" name="layer" checked={!month && layer === key} onChange={() => onLayer(key)} />
            <span>{label[key]}</span>
          </label>
        ))}
      </fieldset>
      {month ? (
        <p className="note">
          {month.frame ? `The map shows ${monthLabel(month.month)}. The yellow line is the measured shoreline.`
            : `There is no picture for ${monthLabel(month.month)}.`}
        </p>
      ) : (
        <>
          {layer === "change" ? <ChangeLegend lake={lake} /> : <FrequencyLegend />}
          <label className="slider">
            <span>Opacity</span>
            <input type="range" min="0" max="1" step="0.05" value={opacity}
                   onChange={(e) => onOpacity(Number(e.target.value))} />
          </label>
          <p className="note">Click the map for the numbers at one spot.</p>
        </>
      )}
    </section>
  );
}
