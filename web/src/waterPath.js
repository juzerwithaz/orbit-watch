// The shape of the water chart, as SVG path text. Every month is 1 wide, and 100 high means
// `top` hectares. The shape stops where months are missing (cloud, or years never downloaded)
// instead of sloping across them: a gap must look like a gap.

// Stretches of known months in a row, as [first, last] positions.
export function knownRuns(rows) {
  const year = (row) => Number(row.month.slice(0, 4));
  const runs = [];
  rows.forEach((row, i) => {
    if (!row.source) return;
    const previous = rows[i - 1];
    if (previous?.source && year(row) - year(previous) <= 1) runs.at(-1)[1] = i;
    else runs.push([i, i]);
  });
  return runs;
}

// The surface of the water: through the middle of every month, level at both ends of a run,
// so a single month on its own is still one month wide.
export function surface(rows, [first, last], top) {
  const y = (i) => +(100 - (100 * Math.min(rows[i].water_ha, top)) / top).toFixed(2);
  let path = `M${first} ${y(first)}`;
  for (let i = first; i <= last; i++) path += `L${i + 0.5} ${y(i)}`;
  return `${path}L${last + 1} ${y(last)}`;
}
