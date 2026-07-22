import { useEffect, useState } from "react";
import { api } from "./api.js";
import AccountSettings from "./components/AccountSettings.jsx";
import AdminPanel from "./components/AdminPanel.jsx";
import Dashboard from "./components/Dashboard.jsx";
import LoginForm from "./components/LoginForm.jsx";
import RegisterForm from "./components/RegisterForm.jsx";

// Presentation Tier (Section 5). No routing library — the app only has a
// handful of views, so a plain state switch is simpler than adding
// react-router-dom for this.
export default function App() {
  const [view, setView] = useState("checking"); // checking | login | register | authenticated
  const [tab, setTab] = useState("dashboard"); // dashboard | settings | admin
  const [role, setRole] = useState(null);

  function checkSession() {
    api
      .getProfile()
      .then((profile) => {
        setRole(profile.role);
        setView("authenticated");
      })
      .catch(() => setView("login"));
  }

  useEffect(checkSession, []);

  function handleLoggedOut() {
    setRole(null);
    setTab("dashboard");
    setView("login");
  }

  if (view === "checking") {
    return (
      <main style={{ fontFamily: "sans-serif", padding: "2rem" }}>
        <p>Loading...</p>
      </main>
    );
  }

  if (view === "login") {
    return (
      <main style={{ fontFamily: "sans-serif", padding: "2rem", maxWidth: 800, margin: "0 auto" }}>
        <LoginForm onLoggedIn={checkSession} onSwitchToRegister={() => setView("register")} />
      </main>
    );
  }

  if (view === "register") {
    return (
      <main style={{ fontFamily: "sans-serif", padding: "2rem", maxWidth: 800, margin: "0 auto" }}>
        <RegisterForm onSwitchToLogin={() => setView("login")} />
      </main>
    );
  }

  // view === "authenticated"
  return (
    <main style={{ fontFamily: "sans-serif", padding: "2rem", maxWidth: 800, margin: "0 auto" }}>
      <nav style={{ display: "flex", gap: 12, marginBottom: 16, borderBottom: "1px solid #ddd", paddingBottom: 8 }}>
        <button type="button" onClick={() => setTab("dashboard")} disabled={tab === "dashboard"}>
          Dashboard
        </button>
        <button type="button" onClick={() => setTab("settings")} disabled={tab === "settings"}>
          Settings
        </button>
        {role === "ADMIN" && (
          <button type="button" onClick={() => setTab("admin")} disabled={tab === "admin"}>
            Admin
          </button>
        )}
      </nav>

      {tab === "dashboard" && <Dashboard onLoggedOut={handleLoggedOut} />}
      {tab === "settings" && <AccountSettings onLoggedOut={handleLoggedOut} />}
      {tab === "admin" && role === "ADMIN" && <AdminPanel />}
    </main>
  );
}
