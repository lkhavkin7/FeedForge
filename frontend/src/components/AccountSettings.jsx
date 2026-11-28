import { useEffect, useState } from "react";
import { api } from "../api.js";
import { SECTORS } from "../sectors.js";

// Satisfies FR-10, UC-6.
export default function AccountSettings({ onLoggedOut }) {
  const [sectors, setSectors] = useState([]);
  const [deliveryMethod, setDeliveryMethod] = useState("EMAIL");
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [prefsMessage, setPrefsMessage] = useState(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordMessage, setPasswordMessage] = useState(null);
  const [passwordError, setPasswordError] = useState(null);

  const [emailPassword, setEmailPassword] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [emailMessage, setEmailMessage] = useState(null);
  const [emailError, setEmailError] = useState(null);

  useEffect(() => {
    api
      .getProfile()
      .then((profile) => {
        setSectors(profile.sectors);
        setDeliveryMethod(profile.delivery_method);
        setEmail(profile.email);
      })
      .catch((err) => {
        if (err.status === 401) onLoggedOut();
      })
      .finally(() => setLoading(false));
  }, [onLoggedOut]);

  function toggleSector(sector) {
    setSectors((prev) => (prev.includes(sector) ? prev.filter((s) => s !== sector) : [...prev, sector]));
  }

  async function handleSavePreferences(e) {
    e.preventDefault();
    setSavingPrefs(true);
    setPrefsMessage(null);
    try {
      await api.updatePreferences(sectors, deliveryMethod);
      setPrefsMessage("Preferences saved.");
    } catch (err) {
      setPrefsMessage(err.message || "Failed to save preferences.");
    } finally {
      setSavingPrefs(false);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    setPasswordError(null);
    setPasswordMessage(null);
    try {
      await api.changePassword(currentPassword, newPassword);
      setPasswordMessage("Password changed. You're still logged in with a fresh session.");
      setCurrentPassword("");
      setNewPassword("");
    } catch (err) {
      setPasswordError(err.message || "Failed to change password.");
    }
  }

  async function handleChangeEmail(e) {
    e.preventDefault();
    setEmailError(null);
    setEmailMessage(null);
    try {
      const result = await api.changeEmail(emailPassword, newEmail);
      // MUC-3: identical response whether or not the target email was
      // already taken — don't editorialize this on the frontend either.
      setEmailMessage(result.message);
      setEmailPassword("");
    } catch (err) {
      setEmailError(err.message || "Failed to change email.");
    }
  }

  if (loading) return <p className="loading-text">Loading settings...</p>;

  return (
    <div>
      <h1 className="dash-title" style={{ marginBottom: 4 }}>
        Account settings
      </h1>
      <p className="meta-strip">Signed in as {email}</p>

      <form onSubmit={handleSavePreferences} className="settings-section">
        <h3 className="settings-heading">Sectors</h3>
        {SECTORS.map((s) => (
          <label key={s} className="checkbox-row">
            <input type="checkbox" checked={sectors.includes(s)} onChange={() => toggleSector(s)} />
            {s.replace("_", " ")}
          </label>
        ))}

        <h3 className="settings-heading" style={{ marginTop: 20 }}>
          Delivery method
        </h3>
        <label className="radio-row">
          <input
            type="radio"
            name="delivery"
            value="EMAIL"
            checked={deliveryMethod === "EMAIL"}
            onChange={(e) => setDeliveryMethod(e.target.value)}
          />
          Email digest + dashboard
        </label>
        <label className="radio-row">
          <input
            type="radio"
            name="delivery"
            value="DASHBOARD"
            checked={deliveryMethod === "DASHBOARD"}
            onChange={(e) => setDeliveryMethod(e.target.value)}
          />
          Dashboard only
        </label>

        <button type="submit" className="btn btn-primary" disabled={savingPrefs} style={{ marginTop: 14 }}>
          {savingPrefs ? "Saving..." : "Save preferences"}
        </button>
        {prefsMessage && <p className="form-success">{prefsMessage}</p>}
      </form>

      <form onSubmit={handleChangePassword} className="settings-section">
        <h3 className="settings-heading">Change password</h3>
        <div className="field">
          <label className="field-label" htmlFor="current-password">
            Current password
          </label>
          <input
            id="current-password"
            type="password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="new-password">
            New password
          </label>
          <input
            id="new-password"
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
            minLength={8}
          />
        </div>
        <button type="submit" className="btn btn-primary">
          Change password
        </button>
        {passwordError && <p className="form-error">{passwordError}</p>}
        {passwordMessage && <p className="form-success">{passwordMessage}</p>}
      </form>

      <form onSubmit={handleChangeEmail} className="settings-section">
        <h3 className="settings-heading">Change email</h3>
        <div className="field">
          <label className="field-label" htmlFor="email-current-password">
            Current password
          </label>
          <input
            id="email-current-password"
            type="password"
            value={emailPassword}
            onChange={(e) => setEmailPassword(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="new-email">
            New email
          </label>
          <input id="new-email" type="email" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} required />
        </div>
        <button type="submit" className="btn btn-primary">
          Change email
        </button>
        {emailError && <p className="form-error">{emailError}</p>}
        {emailMessage && <p className="form-success">{emailMessage}</p>}
      </form>
    </div>
  );
}