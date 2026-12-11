// Vite: the development server and build tool for the React app.
// While developing, the app runs on http://localhost:5173 and our Python API on :8000.
// The proxy forwards API addresses to Python, so the app can just fetch("/lakes") — the same
// address it will use once FastAPI serves the built app itself.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const api = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()], // lets Vite understand JSX (HTML-like tags inside JavaScript)
  server: { proxy: { "/lakes": api, "/jobs": api, "/search": api } },
});
