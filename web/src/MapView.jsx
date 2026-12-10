// The map: satellite (or street) background, the selected lake's change on top, and the
// box being drawn for a new request.
//
// MapLibre is not a React library: it manages its own <canvas>. So React only gives it a
// <div> to live in (useRef), creates it once (useEffect with []), and then each useEffect
// below passes ONE kind of change to it when that prop changes.

import { useEffect, useRef, useState } from "react";
import { Map as MapLibreMap, NavigationControl, ScaleControl, setWorkerUrl } from "maplibre-gl";
// MapLibre does heavy work (decoding tiles) in a background "worker" script, which it looks
// for next to its own file. Bundlers move files around, so tell it where the worker is:
// "?url" makes Vite copy the file into the build and give us its final address.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

setWorkerUrl(workerUrl);

const BASEMAPS = {
  satellite: {
    tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
    attribution: "Imagery © Esri, Maxar, Earthstar Geographics",
    maxzoom: 19,
  },
  streets: {
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors",
    maxzoom: 19,
  },
};

const EMPTY = { type: "FeatureCollection", features: [] };

// [west, south, east, north] -> a GeoJSON rectangle MapLibre can draw.
function boxShape(box) {
  if (!box) return EMPTY;
  const [w, s, e, n] = box;
  return {
    type: "Feature",
    geometry: { type: "Polygon", coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]] },
  };
}

// Two clicked corners (any order) -> [west, south, east, north].
const toBox = (a, b) => [
  Math.min(a.lng, b.lng), Math.min(a.lat, b.lat), Math.max(a.lng, b.lng), Math.max(a.lat, b.lat),
];

export default function MapView({ lake, overlayVersion, opacity, basemap, drawing, box, onBoxDrawn }) {
  const container = useRef(null);
  const map = useRef(null);
  const [ready, setReady] = useState(false);
  const firstCorner = useRef(null);
  const onBoxDrawnRef = useRef(onBoxDrawn); // always the latest callback, for map events
  onBoxDrawnRef.current = onBoxDrawn;

  // Create the map once.
  useEffect(() => {
    const m = new MapLibreMap({
      container: container.current,
      center: [80.1, 13.0], // Chennai
      zoom: 9,
      style: {
        version: 8,
        sources: Object.fromEntries(
          Object.entries(BASEMAPS).map(([id, b]) => [id, { type: "raster", tileSize: 256, ...b }]),
        ),
        layers: Object.keys(BASEMAPS).map((id) => ({
          id, type: "raster", source: id,
          layout: { visibility: id === "satellite" ? "visible" : "none" },
        })),
      },
    });
    m.addControl(new NavigationControl(), "top-right");
    m.addControl(new ScaleControl(), "bottom-right");
    m.on("load", () => {
      m.addSource("box", { type: "geojson", data: EMPTY });
      m.addLayer({ id: "box-fill", type: "fill", source: "box",
                   paint: { "fill-color": "#ffd400", "fill-opacity": 0.12 } });
      m.addLayer({ id: "box-line", type: "line", source: "box",
                   paint: { "line-color": "#ffd400", "line-width": 2 } });
      setReady(true);
    });
    map.current = m;
    return () => m.remove(); // React removed the component: free the map
  }, []);

  // Background: show one basemap, hide the other.
  useEffect(() => {
    if (!ready) return;
    for (const id of Object.keys(BASEMAPS)) {
      map.current.setLayoutProperty(id, "visibility", id === basemap ? "visible" : "none");
    }
  }, [ready, basemap]);

  // The selected lake's change picture, laid on the map at its 4 corners.
  useEffect(() => {
    if (!ready) return;
    const m = map.current;
    if (m.getLayer("change")) m.removeLayer("change");
    if (m.getSource("change")) m.removeSource("change");
    if (!lake) return;
    m.addSource("change", {
      type: "image",
      // ?v= changes when a job re-processes the lake, so the browser can't show an old copy.
      url: `/lakes/${lake.lake}/overlay.png?v=${overlayVersion}`,
      coordinates: lake.overlay_corners,
    });
    // Insert below the drawn box, so the box stays visible on top.
    m.addLayer({ id: "change", type: "raster", source: "change",
                 paint: { "raster-resampling": "nearest", "raster-fade-duration": 0 } }, "box-fill");
    const [[w, n], , [e, s]] = lake.overlay_corners;
    m.fitBounds([[w, s], [e, n]], { padding: 40, duration: 1200 });
  }, [ready, lake, overlayVersion]);

  // Opacity slider.
  useEffect(() => {
    if (ready && map.current.getLayer("change")) {
      map.current.setPaintProperty("change", "raster-opacity", opacity);
    }
  }, [ready, lake, opacity]);

  // The request box (drawn, or being drawn).
  useEffect(() => {
    if (ready) map.current.getSource("box").setData(boxShape(box));
  }, [ready, box]);

  // Drawing: first click = one corner, mouse move = preview, second click = done.
  useEffect(() => {
    if (!ready || !drawing) return;
    const m = map.current;
    firstCorner.current = null;
    m.getCanvas().style.cursor = "crosshair";
    const onClick = (e) => {
      if (!firstCorner.current) {
        firstCorner.current = e.lngLat;
      } else {
        onBoxDrawnRef.current(toBox(firstCorner.current, e.lngLat));
        firstCorner.current = null;
      }
    };
    const onMove = (e) => {
      if (firstCorner.current) m.getSource("box").setData(boxShape(toBox(firstCorner.current, e.lngLat)));
    };
    m.on("click", onClick);
    m.on("mousemove", onMove);
    return () => { // drawing finished or cancelled: stop listening
      m.off("click", onClick);
      m.off("mousemove", onMove);
      m.getCanvas().style.cursor = "";
    };
  }, [ready, drawing]);

  return <div ref={container} className="map" />;
}
