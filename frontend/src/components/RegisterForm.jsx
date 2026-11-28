import { useState } from "react";
import { api } from "../api.js";
import BrandMark from "./BrandMark.jsx";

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
    <div className="auth-card">
      <div className="auth-brand">
        <BrandMark />
        <span className="brand-word">FEEDFORGE</span>
      </div>
      <h2 className="auth-title">Register</h2>
      <form onSubmit={handleSubmit}>
        <div className="field">
          <label className="field-label" htmlFor="register-email">
            Email
          </label>
          <input
            id="register-email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="register-password">
            Password
          </label>
          <input
            id="register-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={8}
          />
          <p className="hint">At least 8 characters, including a digit.</p>
        </div>
        {error && <p className="form-error">{error}</p>}
        {message && <p className="form-success">{message}</p>}
        <button type="submit" className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? "Submitting..." : "Register"}
        </button>
      </form>
      <p className="auth-switch">
        Already have an account?{" "}
        <button type="button" className="btn-link" onClick={onSwitchToLogin}>
          Log in
        </button>
      </p>
    </div>
  );
}