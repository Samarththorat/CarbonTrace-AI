import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import {
  Activity,
  BarChart,
  BoxArrowRight,
  ChatDots,
  ChevronDown,
  Cpu,
  Database,
  FileEarmarkPdf,
  Leaf,
  Lightbulb,
  List,
  Moon,
  Search,
  Sliders,
  Speedometer2,
  Sun,
  Upload,
  X,
} from "react-bootstrap-icons";

const mainItems = [
  { label: "Dashboard", to: "/dashboard", icon: Speedometer2 },
  { label: "Upload Data", to: "/data-import", icon: Upload },
  { label: "Analytics", to: "/energy", icon: BarChart },
  { label: "Insights", to: "/insights", icon: Lightbulb },
  { label: "Recommendations", to: "/recommendations", icon: Activity },
  { label: "Reports", to: "/reports", icon: FileEarmarkPdf },
];

const advancedItems = [
  { label: "Devices", to: "/devices", icon: Cpu },
  { label: "Applications", to: "/applications", icon: Activity },
  { label: "Data Sources", to: "/data-sources", icon: Database },
  { label: "Investigations", to: "/investigations", icon: Search },
  { label: "AI Assistant", to: "/assistant", icon: ChatDots },
  { label: "Optimization", to: "/optimization", icon: Sliders },
];

const pageNames = {
  "/dashboard": "Dashboard",
  "/data-import": "Upload Data",
  "/energy": "Analytics",
  "/carbon": "Analytics",
  "/insights": "Insights",
  "/recommendations": "Recommendations",
  "/reports": "Reports",
  "/devices": "Devices",
  "/applications": "Applications",
  "/data-sources": "Data Sources",
  "/investigations": "Investigations",
  "/assistant": "AI Assistant",
  "/optimization": "Optimization",
};

function isAdvancedPath(pathname) {
  return advancedItems.some((item) => item.to === pathname);
}

export default function AppLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [dark, setDark] = useState(() => localStorage.getItem("carbontrace_theme") === "dark");
  const [advancedOpen, setAdvancedOpen] = useState(() => isAdvancedPath(location.pathname));
  const [mobileNavState, setMobileNavState] = useState({ locationKey: location.key, open: false });
  const mobileNavOpen = mobileNavState.locationKey === location.key && mobileNavState.open;
  const advancedActive = isAdvancedPath(location.pathname);
  const pageName = pageNames[location.pathname] || "Dashboard";

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("carbontrace_theme", dark ? "dark" : "light");
  }, [dark]);

  const closeMobileNav = () => setMobileNavState({ locationKey: location.key, open: false });

  return (
    <div className="app-shell">
      {mobileNavOpen && (
        <button
          className="mobile-nav-backdrop"
          type="button"
          aria-label="Close navigation menu"
          onClick={closeMobileNav}
        />
      )}
      <aside className={`sidebar ${mobileNavOpen ? "mobile-open" : ""}`} id="app-sidebar">
        <NavLink to="/dashboard" className="brand" onClick={closeMobileNav}>
          <span className="brand-mark"><Leaf aria-hidden="true" /></span>
          <span><strong>CarbonTrace</strong><small>AI</small></span>
        </NavLink>

        <nav className="side-nav" aria-label="Main navigation">
          <div className="main-nav-items">
            {mainItems.map(({ label, to, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end
                onClick={closeMobileNav}
                className={({ isActive }) => {
                  const analyticsActive = to === "/energy" && location.pathname === "/carbon";
                  return `nav-item ${isActive || analyticsActive ? "active" : ""}`;
                }}
              >
                <Icon aria-hidden="true" /><span>{label}</span>
              </NavLink>
            ))}
            <div className="nav-submenu" aria-label="Analytics pages">
              <NavLink
                to="/carbon"
                onClick={closeMobileNav}
                className={({ isActive }) => `nav-subitem ${isActive ? "active" : ""}`}
              >
                Carbon analytics
              </NavLink>
            </div>
          </div>

          <section className="advanced-tools">
            <button
              className={`advanced-toggle ${advancedActive ? "active" : ""}`}
              type="button"
              aria-expanded={advancedOpen}
              aria-controls="advanced-tools-links"
              onClick={() => setAdvancedOpen((open) => !open)}
            >
              <Sliders aria-hidden="true" />
              <span>Advanced Tools</span>
              <ChevronDown className={advancedOpen ? "expanded" : ""} aria-hidden="true" />
            </button>
            <div className="advanced-links" id="advanced-tools-links" hidden={!advancedOpen}>
              {advancedItems.map(({ label, to, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end
                  onClick={() => {
                    setAdvancedOpen(true);
                    closeMobileNav();
                  }}
                  className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
                >
                  <Icon aria-hidden="true" /><span>{label}</span>
                </NavLink>
              ))}
            </div>
          </section>
        </nav>

        <div className="sidebar-footer">
          <button className="nav-item logout" type="button" onClick={logout}>
            <BoxArrowRight aria-hidden="true" /><span>Sign out</span>
          </button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-heading">
            <button
              className="icon-button mobile-menu-button"
              type="button"
              aria-label={mobileNavOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileNavOpen}
              aria-controls="app-sidebar"
              onClick={() => setMobileNavState({ locationKey: location.key, open: !mobileNavOpen })}
            >
              {mobileNavOpen ? <X aria-hidden="true" /> : <List aria-hidden="true" />}
            </button>
            <div><span className="eyebrow">Sustainability intelligence</span><h1>{pageName}</h1></div>
          </div>
          <div className="topbar-actions">
            <button
              className="icon-button"
              type="button"
              onClick={() => setDark((value) => !value)}
              aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
              aria-pressed={dark}
            >
              {dark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
            </button>
            <div className="profile">
              <span className="avatar" aria-hidden="true">{user?.name?.slice(0, 1)?.toUpperCase() || "U"}</span>
              <span><strong>{user?.name}</strong><small>{user?.organization}</small></span>
            </div>
          </div>
        </header>
        <div className="page-content"><Outlet /></div>
      </main>
    </div>
  );
}
