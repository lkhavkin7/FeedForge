import { useEffect, useState } from "react";
import { api } from "./api.js";
import Dashboard from "./components/Dashboard.jsx";
import LoginForm from "./components/LoginForm.jsx";
import RegisterForm from "./components/RegisterForm.jsx";

// Presentation Tier (Section 5). No routing library — the app only has
// three views, so a plain state switch is simpler than adding
// react-router-dom for this.
export default function App() {
  const [view, setView] = useState("checking"); // checking | login | register | dashboard

  useEffect(() => {
    // There's no dedicated "am I logged in" endpoint; a protected route
    // that 401s when there's no valid session cookie serves the same
    // purpose without adding one.
    api
      .getArticles()
      .then(() => setView("dashboard"))
      .catch(() => setView("login"));
  }, []);

  if (view === "checking") {
    return (
      <main style={{ fontFamily: "sans-serif", padding: "2rem" }}>
        <p>Loading...</p>
      </main>
    );
  }

  return (
    <main style={{ fontFamily: "sans-serif", padding: "2rem", maxWidth: 800, margin: "0 auto" }}>
      {view === "login" && (
        <LoginForm onLoggedIn={() => setView("dashboard")} onSwitchToRegister={() => setView("register")} />
      )}
      {view === "register" && <RegisterForm onSwitchToLogin={() => setView("login")} />}
      {view === "dashboard" && <Dashboard onLoggedOut={() => setView("login")} />}
    </main>
  );
}
