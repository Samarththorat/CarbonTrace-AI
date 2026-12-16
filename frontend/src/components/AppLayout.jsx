import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import {
  Activity, BarChart, BoxArrowRight, ChatDots, Cpu, Database, FileEarmarkPdf, Leaf, Lightbulb, Moon, Search, Sliders, Speedometer2, Sun, Upload
} from "react-bootstrap-icons";

const navItems = [
  { label: "Overview", to: "/dashboard", icon: Speedometer2 },
  { label: "Data sources", to: "/data-sources", icon: Database },
  { label: "Data import", to: "/data-import", icon: Upload },
  { label: "Devices", to: "/devices", icon: Cpu },
  { label: "Applications", to: "/applications", icon: Activity },
  { label: "Energy analytics", to: "/energy", icon: BarChart },
  { label: "Carbon analytics", to: "/carbon", icon: Leaf },
  { label: "Investigations", to: "/investigations", icon: Search },
  { label: "Recommendations", to: "/recommendations", icon: Lightbulb },
  { label: "AI assistant", to: "/assistant", icon: ChatDots },
  { label: "Optimization", to: "/optimization", icon: Sliders },
  { label: "Reports", to: "/reports", icon: FileEarmarkPdf },
];

export default function AppLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [dark, setDark] = useState(() => localStorage.getItem("carbontrace_theme") === "dark");

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("carbontrace_theme", dark ? "dark" : "light");
  }, [dark]);

  const pageName = navItems.find((item) => item.to === location.pathname)?.label || "Overview";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <NavLink to="/dashboard" className="brand">
          <span className="brand-mark"><Leaf /></span>
          <span><strong>CarbonTrace</strong><small>AI</small></span>
        </NavLink>
        <nav className="side-nav" aria-label="Primary navigation">
          {navItems.map(({ label, to, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}>
              <Icon /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <button className="nav-item logout" onClick={logout}><BoxArrowRight /><span>Sign out</span></button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div><span className="eyebrow">Sustainability intelligence</span><h1>{pageName}</h1></div>
          <div className="topbar-actions">
            <button className="icon-button" onClick={() => setDark((value) => !value)} aria-label="Toggle theme">
              {dark ? <Sun /> : <Moon />}
            </button>
            <div className="profile">
              <span className="avatar">{user?.name?.slice(0, 1)?.toUpperCase() || "U"}</span>
              <span><strong>{user?.name}</strong><small>{user?.organization}</small></span>
            </div>
          </div>
        </header>
        <div className="page-content"><Outlet /></div>
      </main>
    </div>
  );
}
