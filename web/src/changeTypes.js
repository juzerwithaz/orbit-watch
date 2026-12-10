// The change types, in the order we show them. Colours MUST match CHANGE_COLOURS in
// pipeline/change.py (they were checked for colour-blind separation there).
export const CHANGE_TYPES = [
  { key: "lost water", colour: "#d6453d", note: "usually water before, rarely now" },
  { key: "new water", colour: "#2166c4", note: "rarely water before, usually now" },
  { key: "permanent water", colour: "#5b9bd5", note: "usually water in both periods" },
];

export const hectares = (ha) =>
  `${ha.toLocaleString("en", { maximumFractionDigits: ha < 10 ? 1 : 0 })} ha`;

export const period = (years) => (years.length > 1 ? `${years[0]}–${years.at(-1)}` : years[0]);
