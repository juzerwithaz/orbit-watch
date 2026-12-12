// Every call to our Python API in one place. Each returns the JSON reply, or throws an Error
// carrying the API's plain message (FastAPI puts it in "detail").

async function call(path, options) {
  const res = await fetch(path, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    // 422 from FastAPI's own type checks is a list of problems; ours is a plain string.
    const detail = Array.isArray(body.detail)
      ? body.detail.map((d) => `${d.loc.at(-1)}: ${d.msg}`).join("; ")
      : body.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return body;
}

export const listLakes = () => call("/lakes");
export const getLake = (name) => call(`/lakes/${name}`);
export const getJob = (id) => call(`/jobs/${id}`);
export const searchPlaces = (q) => call(`/search?q=${encodeURIComponent(q)}`);
export const getPoint = (name, lon, lat) => call(`/lakes/${name}/at?lon=${lon}&lat=${lat}`);
export const postJob = (request) =>
  call("/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
export const getWikipedia = (name) => call(`/lakes/${name}/wikipedia`);
