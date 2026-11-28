import { useState } from "react";
import { api } from "../api.js";
import BrandMark from "./BrandMark.jsx";

export default function LoginForm({ onLoggedIn, onSwitchToRegister }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.login(email, password);
      onLoggedIn();
    } catch (err) {
      // UC-4/MUC-1: the backend already returns a generic message for
      // every failure branch (unknown email, locked account, wrong
      // password) — just surface it as-is, don't editorialize.
      setError(err.message || "Login failed.");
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
      <h2 className="auth-title">Log in</h2>
      <form onSubmit={handleSubmit}>
        <div className="field">
          <label className="field-label" htmlFor="login-email">
            Email
          </label>
          <input id="login-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="login-password">
            Password
          </label>
          <input
            id="login-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>
        {error && <p className="form-error">{error}</p>}
        <button type="submit" className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? "Logging in..." : "Log in"}
        </button>
      </form>
      <p className="auth-switch">
        No account?{" "}
        <button type="button" className="btn-link" onClick={onSwitchToRegister}>
          Register
        </button>
      </p>
    </div>
  );
}