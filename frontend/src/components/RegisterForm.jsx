import { useState } from "react";
import { api } from "../api.js";

export default function RegisterForm({ onSwitchToLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState(null);
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setSubmitting(true);
    try {
      const result = await api.register(email, password);
      // MUC-3: this message is identical whether or not the email already
      // existed — never replace it with a "success"/"already registered"
      // distinction on the frontend either.
      setMessage(result.message);
    } catch (err) {
      // Only password-strength (400) reaches here — the duplicate-email
      // case never throws, by design (Section 7.0 step 4).
      setError(err.message || "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} style={{ maxWidth: 320 }}>
      <h2>Register</h2>
      <label style={{ display: "block", marginBottom: 8 }}>
        Email
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          style={{ display: "block", width: "100%" }}
        />
      </label>
      <label style={{ display: "block", marginBottom: 8 }}>
        Password
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={8}
          style={{ display: "block", width: "100%" }}
        />
      </label>
      <p style={{ fontSize: 12, color: "#666" }}>At least 8 characters, including a digit.</p>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      {message && <p style={{ color: "green" }}>{message}</p>}
      <button type="submit" disabled={submitting}>
        {submitting ? "Submitting..." : "Register"}
      </button>
      <p>
        Already have an account?{" "}
        <button type="button" onClick={onSwitchToLogin}>
          Log in
        </button>
      </p>
    </form>
  );
}
