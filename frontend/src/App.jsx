import { useEffect, useState } from "react";
import { api } from "./api.js";
import AccountSettings from "./components/AccountSettings.jsx";
import AdminPanel from "./components/AdminPanel.jsx";
import BrandMark from "./components/BrandMark.jsx";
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
    return <div className="shell-loading">Loading feedforge...</div>;
  }

  if (view === "login") {
    return (
      <div className="auth-shell">
        <LoginForm onLoggedIn={checkSession} onSwitchToRegister={() => setView("register")} />
      </div>
    );
  }

  if (view === "register") {
    return (
      <div className="auth-shell">
        <RegisterForm onSwitchToLogin={() => setView("login")} />
      </div>
    );
  }

  // view === "authenticated"
  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <BrandMark />
          <span className="brand-word">FEEDFORGE</span>
        </div>
        <nav className="topnav">
          <button
            type="button"
            className={`navlink${tab === "dashboard" ? " active" : ""}`}
            onClick={() => setTab("dashboard")}
            disabled={tab === "dashboard"}
          >
            Dashboard
          </button>
          <button
            type="button"
            className={`navlink${tab === "settings" ? " active" : ""}`}
            onClick={() => setTab("settings")}
            disabled={tab === "settings"}
          >
            Settings
          </button>
          {role === "ADMIN" && (
            <button
              type="button"
              className={`navlink${tab === "admin" ? " active" : ""}`}
              onClick={() => setTab("admin")}
              disabled={tab === "admin"}
            >
              Admin
            </button>
          )}
        </nav>
      </header>

      <main className="content">
        {tab === "dashboard" && <Dashboard onLoggedOut={handleLoggedOut} />}
        {tab === "settings" && <AccountSettings onLoggedOut={handleLoggedOut} />}
        {tab === "admin" && role === "ADMIN" && <AdminPanel />}
      </main>
    </div>
  );
}