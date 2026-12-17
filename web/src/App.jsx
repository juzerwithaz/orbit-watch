// The whole app: top bar, map with its card, report on the right, water profile below.
// App holds the shared state (which lake, the drawn box, ...) and passes it down as props;
// child components report back through the on... functions.

import { useEffect, useState } from "react";
import { getLake, getPoint, listLakes } from "./api.js";
import { CHANGE_TYPES, percent, period } from "./changeTypes.js";
import LakeDetails from "./LakeDetails.jsx";
import LakeList from "./LakeList.jsx";
import MapCard from "./MapCard.jsx";
import MapView from "./MapView.jsx";
import RequestForm from "./RequestForm.jsx";
import SearchBox from "./SearchBox.jsx";
import Timeline from "./Timeline.jsx";

// "Hussain Sagar" -> "hussain_sagar": a valid lake name for the request form.
const toName = (place) =>
  place.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") // é -> e
    .replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40);

export default function App() {
  const [lakes, setLakes] = useState(null); // null = still loading
  const [selected, setSelected] = useState(null); // lake name
  const [lake, setLake] = useState(null);         // its full details
  const [overlayVersion, setOverlayVersion] = useState(Date.now());
  const [layer, setLayer] = useState("change");
  const [month, setMonth] = useState(null); // "2019-06" = that month's picture; null = the layer
  const [opacity, setOpacity] = useState(0.85);
  const [basemap, setBasemap] = useState("satellite");
  const [drawing, setDrawing] = useState(false);
  const [box, setBox] = useState(null);
  const [focus, setFocus] = useState(null); // a box for the map to fly to
  const [suggestedName, setSuggestedName] = useState(null);
  const [adding, setAdding] = useState(false); // right side: the "Add a lake" form, or the report
  const [error, setError] = useState(null);

  const refreshLakes = () => listLakes().then(setLakes).catch((e) => setError(e.message));

  // On start: open the lake named in the address (#puzhal_lake), or else the one that changed
  // most, of those that have monthly pictures to play.
  useEffect(() => {
    listLakes()
      .then((list) => {
        setLakes(list);
        const withPictures = list.filter((l) => l.cover);
        const changed = ({ hectares: ha }) => ha["lost water"] + ha.drier + ha["new water"] + ha.wetter;
        const first = list.find((l) => `#${l.name}` === location.hash)
          ?? (withPictures.length ? withPictures : list).sort((a, b) => changed(b) - changed(a))[0];
        if (first) setSelected(first.name);
      })
      .catch((e) => setError(`Can't reach the API (${e.message}). Start it, then reload this page.`));
  }, []);

  // Whenever the selection changes, fetch that lake's details.
  useEffect(() => {
    if (!selected) return;
    history.replaceState(null, "", `#${selected}`); // a reload or a shared link opens it again
    setMonth(null);
    getLake(selected).then(setLake).catch((e) => setError(e.message));
  }, [selected, overlayVersion]);

  // Map click -> that spot's numbers, as the HTML for the map's popup (null = nothing).
  async function pointInfo({ lng, lat }) {
    if (!lake) return null;
    try {
      const v = await getPoint(lake.lake, lng, lat);
      const colour = CHANGE_TYPES.find((t) => t.key === v.change)?.colour ?? "transparent";
      return `
        <div class="popup-row"><span>Water ${period(lake.before)}</span><b>${percent(v.water_before)}</b></div>
        <div class="popup-row"><span>Water ${period(lake.after)}</span><b>${percent(v.water_after)}</b></div>
        <div class="popup-row"><span><span class="swatch" style="background:${colour}"></span> ${v.change}</span></div>`;
    } catch {
      return null; // outside the lake's area: no popup
    }
  }

  // A search result was picked: fly there, draw its box, and suggest a name.
  function placePicked(place) {
    setDrawing(false);
    setAdding(true);
    setBox(place.bbox);
    setFocus({ bbox: place.bbox, at: Date.now() }); // "at": fly again even to the same place
    setSuggestedName({ name: toName(place.name), at: Date.now() });
  }

  // The map shows one picture: a month's photo or radar image, or else the chosen layer.
  // ?v= changes when a job re-processes the lake, so the browser can't show an old copy.
  const frameUrl = (m) => `/lakes/${lake.lake}/frames/${m}.webp?v=${overlayVersion}`;
  const now = lake?.timeline.find((r) => r.month === month);
  const picture = !lake ? null : !now ? `/lakes/${lake.lake}/overlay/${layer}.png?v=${overlayVersion}`
    : now.frame ? frameUrl(month) : null;

  function jobDone(name) {
    refreshLakes();
    setBox(null);
    setOverlayVersion(Date.now()); // fresh results: make the map reload the picture
    setSelected(name);
    setAdding(false);
  }

  return (
    <div className="app">
      <header className="top">
        <h1>
          {/* The mark: a round satellite view, half full of water. */}
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="10" /><path d="M2 12a10 10 0 0 0 20 0z" />
          </svg>
          OrbitWatch
        </h1>
        <LakeList lakes={lakes} selected={selected}
                  onSelect={(name) => { setSelected(name); setAdding(false); }} />
        <SearchBox onPick={placePicked} />
        <button type="button" className="add" aria-pressed={adding} onClick={() => setAdding(!adding)}>
          Add a lake
        </button>
      </header>

      <main className="map-area">
        <MapView lake={lake} picture={picture} opacity={now ? 1 : opacity} smooth={Boolean(now)}
                 onPointClick={pointInfo}
                 basemap={basemap} drawing={drawing} box={box} focus={focus}
                 onBoxDrawn={(b) => { setBox(b); setDrawing(false); }} />
        <fieldset className="segments basemaps">
          <legend>Background</legend>
          {[["satellite", "Satellite"], ["streets", "Streets"]].map(([id, label]) => (
            <label key={id}>
              <input type="radio" name="basemap" checked={id === basemap} onChange={() => setBasemap(id)} />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
      </main>
      {lake && !adding && <MapCard lake={lake} layer={layer} month={now}
                        onLayer={(l) => { setMonth(null); setLayer(l); }}
                        opacity={opacity} onOpacity={setOpacity} />}

      <aside className="side" aria-label={adding ? "Add a lake" : "Report"}>
        {error && <p className="error" role="alert">{error}</p>}
        <RequestForm
          open={adding}
          onOpen={() => setAdding(true)}
          onClose={() => setAdding(false)}
          box={box}
          drawing={drawing}
          onDraw={() => { setBox(null); setDrawing(true); }}
          onCancelDraw={() => setDrawing(false)}
          onClearBox={() => setBox(null)}
          onJobDone={jobDone}
          suggestedName={suggestedName}
        />
        {!adding && lake && <LakeDetails lake={lake} month={month} onMonth={setMonth} frameUrl={frameUrl} />}
        {!adding && !lake && !error && (lakes?.length === 0 ? (
          <div className="report">
            <h2>No lakes yet</h2>
            <p className="lead">Find one with the search at the top, or add one by drawing a box.</p>
          </div>
        ) : <p className="note" role="status">Loading the lake</p>)}
      </aside>

      {lake?.timeline.length > 0 &&
        <Timeline lake={lake} month={month} onMonth={setMonth} frameUrl={frameUrl} />}
    </div>
  );
}
