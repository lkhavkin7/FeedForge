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

  if (loading) return <p>Loading settings...</p>;

  return (
    <div style={{ maxWidth: 480 }}>
      <h2>Account Settings</h2>
      <p style={{ color: "#666" }}>Signed in as {email}</p>

      <form onSubmit={handleSavePreferences} style={{ marginBottom: 24 }}>
        <h3>Sectors</h3>
        {SECTORS.map((s) => (
          <label key={s} style={{ display: "block" }}>
            <input type="checkbox" checked={sectors.includes(s)} onChange={() => toggleSector(s)} />{" "}
            {s.replace("_", " ")}
          </label>
        ))}

        <h3>Delivery method</h3>
        <label style={{ display: "block" }}>
          <input
            type="radio"
            name="delivery"
            value="EMAIL"
            checked={deliveryMethod === "EMAIL"}
            onChange={(e) => setDeliveryMethod(e.target.value)}
          />{" "}
          Email digest + dashboard
        </label>
        <label style={{ display: "block" }}>
          <input
            type="radio"
            name="delivery"
            value="DASHBOARD"
            checked={deliveryMethod === "DASHBOARD"}
            onChange={(e) => setDeliveryMethod(e.target.value)}
          />{" "}
          Dashboard only
        </label>

        <button type="submit" disabled={savingPrefs} style={{ marginTop: 8 }}>
          {savingPrefs ? "Saving..." : "Save preferences"}
        </button>
        {prefsMessage && <p>{prefsMessage}</p>}
      </form>

      <form onSubmit={handleChangePassword} style={{ marginBottom: 24 }}>
        <h3>Change password</h3>
        <label style={{ display: "block", marginBottom: 4 }}>
          Current password
          <input
            type="password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
            style={{ display: "block", width: "100%" }}
          />
        </label>
        <label style={{ display: "block", marginBottom: 4 }}>
          New password
          <input
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
            minLength={8}
            style={{ display: "block", width: "100%" }}
          />
        </label>
        <button type="submit">Change password</button>
        {passwordError && <p style={{ color: "crimson" }}>{passwordError}</p>}
        {passwordMessage && <p style={{ color: "green" }}>{passwordMessage}</p>}
      </form>

      <form onSubmit={handleChangeEmail}>
        <h3>Change email</h3>
        <label style={{ display: "block", marginBottom: 4 }}>
          Current password
          <input
            type="password"
            value={emailPassword}
            onChange={(e) => setEmailPassword(e.target.value)}
            required
            style={{ display: "block", width: "100%" }}
          />
        </label>
        <label style={{ display: "block", marginBottom: 4 }}>
          New email
          <input
            type="email"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            required
            style={{ display: "block", width: "100%" }}
          />
        </label>
        <button type="submit">Change email</button>
        {emailError && <p style={{ color: "crimson" }}>{emailError}</p>}
        {emailMessage && <p style={{ color: "green" }}>{emailMessage}</p>}
      </form>
    </div>
  );
}
