// The change types, in the order we show them. Colours MUST match CHANGE_COLOURS in
// pipeline/change.py (checked there: every pair stays distinguishable, also colour-blind).
// Warm = less water, cool = more water or kept.
export const CHANGE_TYPES = [
  { key: "lost water", colour: "#d6453d", note: "usually water before, rarely now" },
  { key: "drier", colour: "#e8a33d", note: "water at least 30 points less often" },
  { key: "new water", colour: "#1d4f9c", note: "rarely water before, usually now" },
  { key: "wetter", colour: "#21a08b", note: "water at least 30 points more often" },
  { key: "permanent water", colour: "#6aaee6", note: "mostly water in both periods" },
];

// The map layers a user can switch between (names match the API's overlay layers).
export const LAYERS = ["change", "water_before", "water_after"];

export const hectares = (ha) =>
  `${ha.toLocaleString("en", { maximumFractionDigits: ha < 10 ? 1 : 0 })} ha`;

export const period = (years) => (years.length > 1 ? `${years[0]}–${years.at(-1)}` : years[0]);

export const percent = (share) => (share === null ? "not seen clearly" : `${Math.round(share * 100)} % of months`);

// "lake_mead" -> "Lake Mead"
export const title = (name) => name.split("_").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");

// "2019-06" -> "June 2019" (UTC, so no time zone can shift it into May)
export const monthLabel = (month) =>
  new Date(`${month}-01`).toLocaleDateString("en", { month: "long", year: "numeric", timeZone: "UTC" });

// One month of the timeline in words.
export const monthNote = (row) =>
  row.source === "photo" ? `${hectares(row.water_ha)}, seen in a clear photo` :
  row.source === "radar" ? `about ${hectares(row.water_ha)}, measured by radar` :
  "hidden by cloud, not known";
