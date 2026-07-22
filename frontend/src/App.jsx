import { useEffect, useState } from "react";

// Presentation Tier (Section 5). Phase 0: just confirm the frontend can
// reach the backend. Real dashboard (sector filter, keyword search, manual
// refresh — FR-05/FR-06/UC-3/UC-5) ships in Phase 4.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export default function App() {
  const [health, setHealth] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch(`${API_BASE_URL}/health`)
      .then((res) => res.json())
      .then(setHealth)
      .catch((err) => setError(String(err)));
  }, []);

  return (
    <main style={{ fontFamily: "sans-serif", padding: "2rem" }}>
      <h1>FeedForge</h1>
      <p>Daily news digest platform — Phase 0 scaffold.</p>
      {health && (
        <p>
          Backend status: <strong>{health.status}</strong> (mock_mode: {String(health.mock_mode)})
        </p>
      )}
      {error && <p style={{ color: "crimson" }}>Backend unreachable: {error}</p>}
    </main>
  );
}
