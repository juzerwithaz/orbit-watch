// The whole app: side panel on the left, map on the right.
// App holds the shared state (which lake, the drawn box, ...) and passes it down as props;
// child components report back through the on... functions.

import { useEffect, useState } from "react";
import { getLake, getPoint, listLakes } from "./api.js";
import { CHANGE_TYPES, percent, period } from "./changeTypes.js";
import LakeDetails from "./LakeDetails.jsx";
import LakeList from "./LakeList.jsx";
import MapView from "./MapView.jsx";
import RequestForm from "./RequestForm.jsx";
import SearchBox from "./SearchBox.jsx";

// "Hussain Sagar" -> "hussain_sagar": a valid lake name for the request form.
const toName = (place) =>
  place.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") // é -> e
    .replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40);

export default function App() {
  const [lakes, setLakes] = useState([]);
  const [selected, setSelected] = useState(null); // lake name
  const [lake, setLake] = useState(null);         // its full details
  const [overlayVersion, setOverlayVersion] = useState(Date.now());
  const [layer, setLayer] = useState("change");
  const [opacity, setOpacity] = useState(0.85);
  const [basemap, setBasemap] = useState("satellite");
  const [drawing, setDrawing] = useState(false);
  const [box, setBox] = useState(null);
  const [focus, setFocus] = useState(null); // a box for the map to fly to
  const [suggestedName, setSuggestedName] = useState(null);
  const [error, setError] = useState(null);

  const refreshLakes = () => listLakes().then(setLakes).catch((e) => setError(e.message));

  // On start: load the lake list and select the first lake.
  useEffect(() => {
    listLakes()
      .then((list) => {
        setLakes(list);
        if (list.length) setSelected(list[0].name);
      })
      .catch((e) => setError(`Can't reach the API: ${e.message}`));
  }, []);

  // Whenever the selection changes, fetch that lake's details.
  useEffect(() => {
    if (!selected) return;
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
    setBox(place.bbox);
    setFocus({ bbox: place.bbox, at: Date.now() }); // "at": fly again even to the same place
    setSuggestedName({ name: toName(place.name), at: Date.now() });
  }

  function jobDone(name) {
    refreshLakes();
    setBox(null);
    setOverlayVersion(Date.now()); // fresh results: make the map reload the picture
    setSelected(name);
  }

  return (
    <div className="app">
      <aside className="panel">
        <header>
          <h1>OrbitWatch</h1>
          <p className="muted small">Lasting change in lake water, from free Sentinel-2 images.</p>
        </header>
        {error && <p className="error">{error}</p>}

        <section>
          <h2>Lakes</h2>
          <LakeList lakes={lakes} selected={selected} onSelect={setSelected} />
        </section>

        {lake && <LakeDetails lake={lake} layer={layer} onLayer={setLayer}
                              opacity={opacity} onOpacity={setOpacity} />}

        <RequestForm
          box={box}
          drawing={drawing}
          onDraw={() => { setBox(null); setDrawing(true); }}
          onCancelDraw={() => setDrawing(false)}
          onClearBox={() => setBox(null)}
          onJobDone={jobDone}
          suggestedName={suggestedName}
        />
      </aside>

      <main className="map-area">
        <MapView lake={lake} layer={layer} overlayVersion={overlayVersion} opacity={opacity}
                 onPointClick={pointInfo}
                 basemap={basemap} drawing={drawing} box={box} focus={focus}
                 onBoxDrawn={(b) => { setBox(b); setDrawing(false); }} />
        <SearchBox onPick={placePicked} />
        <div className="basemap-switch">
          {["satellite", "streets"].map((b) => (
            <button key={b} className={b === basemap ? "selected" : ""} onClick={() => setBasemap(b)}>
              {b}
            </button>
          ))}
        </div>
      </main>
    </div>
  );
}
