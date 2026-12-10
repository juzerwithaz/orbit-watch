// The selected lake: its numbers (which double as the map legend) and the opacity slider.
import { CHANGE_TYPES, hectares, period } from "./changeTypes.js";

export default function LakeDetails({ lake, opacity, onOpacity }) {
  const months = (p) => lake.months_used[p].length;
  return (
    <section>
      <h2 className="lake-title">{lake.lake}</h2>
      <p className="muted small">
        Detected lasting change, {period(lake.before)} ({months("before")} clear months) vs{" "}
        {period(lake.after)} ({months("after")} clear months)
      </p>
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
              <td className="num">{hectares(lake.hectares[t.key])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <label className="slider">
        Change layer opacity
        <input type="range" min="0" max="1" step="0.05" value={opacity}
               onChange={(e) => onOpacity(Number(e.target.value))} />
      </label>
      <p className="small">
        <a href={`/lakes/${lake.lake}/map.png`} target="_blank" rel="noreferrer">
          Water-frequency figure ↗
        </a>
      </p>
      <p className="muted small note">
        Shows detected change only. It does not say why water changed (rain, drought,
        construction) or whether anything is legal.
      </p>
    </section>
  );
}
