// The lake picker: the button in the top bar, and the gallery of processed lakes it opens.
// The browser's own "popover" does the opening, closing, Escape key and click-outside.
import { hectares, title, trend } from "./changeTypes.js";

export default function LakeList({ lakes, selected, onSelect }) {
  return (
    <>
      <button type="button" className="picker" popoverTarget="lakes" disabled={!lakes?.length}>
        <span>{selected ? title(selected) : lakes ? "No lakes yet" : "Lakes"}</span>
        <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4" /></svg>
      </button>
      <div id="lakes" popover="auto" className="gallery" aria-label="Lakes">
        <ul>
          {lakes?.map((l) => (
            // "key" lets React tell list items apart when the list changes.
            <li key={l.name}>
              <button type="button" className="lake" aria-pressed={l.name === selected}
                      popoverTarget="lakes" popoverTargetAction="hide" onClick={() => onSelect(l.name)}>
                <img src={l.cover ? `/lakes/${l.name}/frames/${l.cover}.webp` : `/lakes/${l.name}/overlay/change.png`}
                     alt="" width="240" height="160" loading="lazy" />
                <span className="lake-name">{title(l.name)}</span>
                <span className="note">
                  {l.figures?.after_ha != null ? `${hectares(l.figures.after_ha)} in a typical month` : "Too few clear months"}
                </span>
                <span className="note">{l.figures && trend(l.figures)}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
