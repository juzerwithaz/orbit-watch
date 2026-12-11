// The change types, in the order we show them. Colours MUST match CHANGE_COLOURS in
// pipeline/change.py (checked there: every pair stays distinguishable, also colour-blind).
// Warm = less water, cool = more water or kept.
export const CHANGE_TYPES = [
  { key: "lost water", colour: "#d6453d", note: "usually water before, rarely now" },
  { key: "drier", colour: "#e8a33d", note: "water at least 30 points less often" },
  { key: "new water", colour: "#1d4f9c", note: "rarely water before, usually now" },
  { key: "wetter", colour: "#21a08b", note: "water at least 30 points more often" },
  { key: "permanent water", colour: "#6aaee6", note: "usually water in both periods" },
];

// The map layers a user can switch between (names match the API's overlay layers).
export const LAYERS = [
  { key: "change", label: "Detected change" },
  { key: "water_before", label: "How often water: before" },
  { key: "water_after", label: "How often water: after" },
];

export const hectares = (ha) =>
  `${ha.toLocaleString("en", { maximumFractionDigits: ha < 10 ? 1 : 0 })} ha`;

export const period = (years) => (years.length > 1 ? `${years[0]}–${years.at(-1)}` : years[0]);

export const percent = (share) => (share === null ? "not seen clearly" : `${Math.round(share * 100)} % of months`);
