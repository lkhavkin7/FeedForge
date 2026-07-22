import { useState } from "react";
import { api } from "../api.js";

// Satisfies UC-7 (audit log review), UC-8 (deactivate), the bonus
// force-unlock action, and RBAC (Section 8) — this component is only
// reachable when App.jsx has already confirmed role === "ADMIN".
export default function AdminPanel() {
  const [entries, setEntries] = useState([]);
  const [eventType, setEventType] = useState("");
  const [actor, setActor] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [targetUserId, setTargetUserId] = useState("");
  const [actionMessage, setActionMessage] = useState(null);

  async function loadAuditLog(e) {
    if (e) e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const result = await api.getAuditLog({ event_type: eventType || undefined, actor: actor || undefined });
      setEntries(result.entries);
    } catch (err) {
      setError(err.message || "Failed to load audit log.");
    } finally {
      setLoading(false);
    }
  }

  async function handleDeactivate() {
    if (!targetUserId) return;
    setActionMessage(null);
    try {
      const result = await api.deactivateUser(targetUserId);
      setActionMessage(result.message);
    } catch (err) {
      setActionMessage(err.message || "Failed to deactivate account.");
    }
  }

  async function handleForceUnlock() {
    if (!targetUserId) return;
    setActionMessage(null);
    try {
      const result = await api.forceUnlockUser(targetUserId);
      setActionMessage(result.message);
    } catch (err) {
      setActionMessage(err.message || "Failed to unlock account.");
    }
  }

  return (
    <div>
      <h2>Admin</h2>

      <section style={{ marginBottom: 24 }}>
        <h3>Account actions</h3>
        <p style={{ fontSize: 13, color: "#666" }}>
          User IDs show up as the "actor" on audit entries once you know which account you're looking for.
        </p>
        <input
          type="number"
          placeholder="User ID"
          value={targetUserId}
          onChange={(e) => setTargetUserId(e.target.value)}
          style={{ marginRight: 8 }}
        />
        <button type="button" onClick={handleDeactivate}>
          Deactivate
        </button>{" "}
        <button type="button" onClick={handleForceUnlock}>
          Force-unlock
        </button>
        {actionMessage && <p>{actionMessage}</p>}
      </section>

      <section>
        <h3>Audit log</h3>
        <form onSubmit={loadAuditLog} style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
          <input
            type="text"
            placeholder="Event type (e.g. LOGIN_SUCCESS)"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
          />
          <input type="text" placeholder="Actor (user id)" value={actor} onChange={(e) => setActor(e.target.value)} />
          <button type="submit" disabled={loading}>
            {loading ? "Loading..." : "Search"}
          </button>
        </form>

        {error && <p style={{ color: "crimson" }}>{error}</p>}

        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead>
            <tr style={{ textAlign: "left", borderBottom: "1px solid #ccc" }}>
              <th>Timestamp</th>
              <th>Type</th>
              <th>Actor</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.id} style={{ borderBottom: "1px solid #eee" }}>
                <td>{new Date(entry.timestamp).toLocaleString()}</td>
                <td>{entry.type}</td>
                <td>{entry.actor}</td>
                <td>{entry.details}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && entries.length === 0 && <p>No entries loaded yet — try Search.</p>}
      </section>
    </div>
  );
}
