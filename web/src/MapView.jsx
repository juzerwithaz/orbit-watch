// The map: satellite (or street) background, the selected lake's change on top, and the
// box being drawn for a new request.
//
// MapLibre is not a React library: it manages its own <canvas>. So React only gives it a
// <div> to live in (useRef), creates it once (useEffect with []), and then each useEffect
// below passes ONE kind of change to it when that prop changes.

import { useEffect, useRef, useState } from "react";
import { Map as MapLibreMap, NavigationControl, Popup, ScaleControl, setWorkerUrl } from "maplibre-gl";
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

export default function MapView({ lake, picture, smooth, opacity, basemap, drawing, box,
                                  focus, onBoxDrawn, onPointClick }) {
  const container = useRef(null);
  const map = useRef(null);
  const [ready, setReady] = useState(false);
  const firstCorner = useRef(null);
  const opened = useRef(false); // has the first lake been shown?
  const onBoxDrawnRef = useRef(onBoxDrawn); // always the latest callback, for map events
  onBoxDrawnRef.current = onBoxDrawn;
  const onPointClickRef = useRef(onPointClick);
  onPointClickRef.current = onPointClick;
  const drawingRef = useRef(drawing);
  drawingRef.current = drawing;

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
    m.addControl(new NavigationControl({ showCompass: false }), "top-right");
    m.addControl(new ScaleControl(), "bottom-right");
    // "style.load", not "load": that one also waits for every background tile to arrive.
    m.on("style.load", () => {
      m.addSource("box", { type: "geojson", data: EMPTY });
      m.addLayer({ id: "box-fill", type: "fill", source: "box",
                   paint: { "fill-color": "#ffd640", "fill-opacity": 0.12 } });
      m.addLayer({ id: "box-line", type: "line", source: "box",
                   paint: { "line-color": "#ffd640", "line-width": 2 } });
      setReady(true);
    });
    // A click (when not drawing a box) asks the API for that spot's numbers and shows them
    // in a small popup at the click.
    m.on("click", async (e) => {
      if (drawingRef.current || !onPointClickRef.current) return;
      const html = await onPointClickRef.current(e.lngLat);
      if (html) new Popup({ closeButton: true, maxWidth: "none" }).setLngLat(e.lngLat).setHTML(html).addTo(m);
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

  // The picture to show for the selected lake (a layer, or one month), laid on the map at its
  // 4 corners. One MapLibre layer called "result": swapping the picture in it keeps the old
  // one on screen until the new one has loaded, so playing through time doesn't flicker.
  useEffect(() => {
    if (!ready) return;
    const m = map.current;
    if (!picture) {
      if (m.getLayer("result")) m.removeLayer("result");
      if (m.getSource("result")) m.removeSource("result");
      return;
    }
    const image = { url: picture, coordinates: lake.overlay_corners };
    if (m.getSource("result")) {
      m.getSource("result").updateImage(image);
      m.setPaintProperty("result", "raster-resampling", smooth ? "linear" : "nearest");
      return;
    }
    m.addSource("result", { type: "image", ...image });
    // Insert below the drawn box, so the box stays visible on top.
    m.addLayer({ id: "result", type: "raster", source: "result",
                 paint: { "raster-resampling": smooth ? "linear" : "nearest", "raster-fade-duration": 0,
                          "raster-opacity": opacity } }, "box-fill");
  }, [ready, lake, picture]);

  // Fly to a lake when a different one is selected (not when only the layer changes). The
  // first one is simply there when the page opens.
  useEffect(() => {
    if (!ready || !lake) return;
    const [[w, n], , [e, s]] = lake.overlay_corners;
    // On a wide map, keep the lake clear of the card on its left (.map-card in styles.css).
    const left = map.current.getContainer().clientWidth > 760 ? 360 : 32;
    map.current.fitBounds([[w, s], [e, n]],
                          { padding: { top: 32, right: 64, bottom: 32, left },
                            duration: opened.current ? 1200 : 0 });
    opened.current = true;
  }, [ready, lake?.lake]);

  // Fly to a searched place.
  useEffect(() => {
    if (!ready || !focus) return;
    const [w, s, e, n] = focus.bbox;
    map.current.fitBounds([[w, s], [e, n]], { padding: 60, duration: 1500 });
  }, [ready, focus]);

  // Opacity slider.
  useEffect(() => {
    if (ready && map.current.getLayer("result")) {
      map.current.setPaintProperty("result", "raster-opacity", opacity);
    }
  }, [ready, picture, opacity]);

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

  return <div ref={container} className="map" role="region" aria-label="Map" />;
}
