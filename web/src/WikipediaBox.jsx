// "Background from Wikipedia": the start of the lake's article, loaded after the panel so a
// slow Wikipedia never holds up our own numbers. Labelled as Wikipedia's text (with link and
// licence): it is context written by people, not something this app measured.
import { useEffect, useState } from "react";
import { getWikipedia } from "./api.js";

export default function WikipediaBox({ lake }) {
  const [state, setState] = useState({ status: "loading" });

  useEffect(() => {
    let current = true;  // ignore a late answer if the user has picked another lake
    setState({ status: "loading" });
    getWikipedia(lake)
      .then((article) => current && setState({ status: article ? "found" : "none", article }))
      .catch(() => current && setState({ status: "error" }));
    return () => { current = false; };
  }, [lake]);

  if (state.status === "loading" || state.status === "none") return null;
  if (state.status === "error") {
    return <section><p className="note">Wikipedia background is unavailable right now.</p></section>;
  }
  const { title, extract, url } = state.article;
  return (
    <section>
      <h3>From Wikipedia</h3>
      <p>{extract}</p>
      <p>
        <a href={url} target="_blank" rel="noreferrer">Read “{title}” on Wikipedia</a>
      </p>
      <p className="note">
        Text from Wikipedia, under{" "}
        <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">
          CC BY-SA 4.0</a>. Not measured by OrbitWatch.
      </p>
    </section>
  );
}
