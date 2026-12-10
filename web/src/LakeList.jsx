// The processed lakes. Clicking one selects it (the map flies there).
import { hectares, period } from "./changeTypes.js";

export default function LakeList({ lakes, selected, onSelect }) {
  if (lakes.length === 0) return <p className="muted">No processed lakes yet.</p>;
  return (
    <ul className="lake-list">
      {lakes.map((l) => (
        // "key" lets React tell list items apart when the list changes.
        <li key={l.name}>
          <button className={l.name === selected ? "lake selected" : "lake"}
                  onClick={() => onSelect(l.name)}>
            <span className="lake-name">{l.name}</span>
            <span className="muted small">
              {period(l.before)} vs {period(l.after)} · lost {hectares(l.hectares["lost water"])},
              new {hectares(l.hectares["new water"])}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
