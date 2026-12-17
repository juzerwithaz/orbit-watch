// Search for a place by name, like a map app. Pressing Enter asks our API (which asks
// OpenStreetMap's Nominatim); picking a result hands it to App, which flies the map there
// and draws a box around it.

import { useState } from "react";
import { searchPlaces } from "./api.js";

export default function SearchBox({ onPick }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null); // null = no search yet
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function submit(e) {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setBusy(true);
    setError(null);
    try {
      setResults(await searchPlaces(query.trim()));
    } catch (err) {
      setError(err.message);
      setResults(null);
    } finally {
      setBusy(false);
    }
  }

  function pick(r) {
    onPick(r);
    setResults(null); // close the list
    setQuery(r.name);
  }

  return (
    <div className="search" onKeyDown={(e) => e.key === "Escape" && setResults(null)}>
      <form onSubmit={submit}>
        <input type="search" value={query} placeholder="Find any lake, e.g. Hussain Sagar"
               aria-label="Search for a place" onChange={(e) => setQuery(e.target.value)} />
        <button type="submit" disabled={busy}>{busy ? "Searching" : "Search"}</button>
      </form>
      {error && <p className="search-msg error">{error}</p>}
      {results && results.length === 0 && <p className="search-msg">No place found. Try adding the city or country.</p>}
      {results && results.length > 0 && (
        <ul className="search-results">
          {results.map((r, i) => (
            <li key={i}>
              <button type="button" onClick={() => pick(r)}>
                <span className="result-name">{r.name}</span>
                <span className="note">{r.kind}, {r.place}</span>
              </button>
            </li>
          ))}
          <li className="note">Search © OpenStreetMap contributors (Nominatim)</li>
        </ul>
      )}
    </div>
  );
}
