// The processed lakes. Clicking one selects it (the map flies there).
import { hectares, title } from "./changeTypes.js";

export default function LakeList({ lakes, selected, onSelect }) {
  if (lakes.length === 0) return <p className="muted">No lakes yet. Search for one on the map to add it.</p>;
  return (
    <ul className="lake-list">
      {lakes.map((l) => (
        // "key" lets React tell list items apart when the list changes.
        <li key={l.name}>
          <button type="button" className="lake" aria-pressed={l.name === selected}
                  onClick={() => onSelect(l.name)}>
            <span className="lake-name">{title(l.name)}</span>
            <span className="muted small">
              lost {hectares(l.hectares["lost water"])}, new {hectares(l.hectares["new water"])}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
