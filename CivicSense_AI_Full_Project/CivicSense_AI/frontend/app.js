// app.js - shared constants/helpers used by every page
const API_BASE = ""; // same-origin, FastAPI serves the frontend too

function fmtDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  return d.toLocaleString();
}
