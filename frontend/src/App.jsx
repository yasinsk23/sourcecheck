import React, { useEffect, useState } from "react";
import { BrowserRouter, Link, NavLink, Route, Routes } from "react-router-dom";
import { Moon, ShieldCheck, Sun } from "lucide-react";
import { applyTheme, readTheme } from "./theme.js";
import HomePage from "./pages/HomePage.jsx";
import ReceiptPage from "./pages/ReceiptPage.jsx";
import DirectoryPage from "./pages/DirectoryPage.jsx";
import QueuePage from "./pages/QueuePage.jsx";
import AdminPage from "./pages/AdminPage.jsx";

export default function App() {
  const [scrolled, setScrolled] = useState(false);
  const [theme, setTheme] = useState(() => readTheme());

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Liquid glass: let the specular highlight follow the pointer across glass surfaces.
  useEffect(() => {
    const selector = ".glass-window, .info-card, .state-card, .stat-card, .page-head, .back-link, .nav-inner";
    let active = null;
    let frame = 0;
    let lastEvent = null;

    const clear = (el) => {
      if (!el) return;
      el.style.removeProperty("--glass-x");
      el.style.removeProperty("--glass-y");
    };
    const paint = () => {
      frame = 0;
      if (!active || !lastEvent) return;
      const rect = active.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = Math.min(100, Math.max(0, ((lastEvent.clientX - rect.left) / rect.width) * 100));
      const y = Math.min(100, Math.max(0, ((lastEvent.clientY - rect.top) / rect.height) * 100));
      active.style.setProperty("--glass-x", `${x.toFixed(1)}%`);
      active.style.setProperty("--glass-y", `${y.toFixed(1)}%`);
    };
    const onMove = (event) => {
      if (event.pointerType === "touch") return;
      const next = event.target instanceof Element ? event.target.closest(selector) : null;
      if (next !== active) {
        clear(active);
        active = next;
      }
      if (!active) return;
      lastEvent = event;
      if (!frame) frame = window.requestAnimationFrame(paint);
    };
    const onLeave = () => {
      clear(active);
      active = null;
    };
    document.addEventListener("pointermove", onMove, { passive: true });
    document.documentElement.addEventListener("pointerleave", onLeave);
    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      clear(active);
      document.removeEventListener("pointermove", onMove);
      document.documentElement.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  return (
    <BrowserRouter>
      <div className="app-shell">
        <header className={`navbar${scrolled ? " is-scrolled" : ""}`}>
          <div className="nav-inner">
            <Link to="/" className="brand" aria-label="SourceCheck home">
              <span className="brand-mark">
                <ShieldCheck size={22} strokeWidth={1.8} />
              </span>
              <span className="brand-text">SourceCheck</span>
            </Link>
            <div className="nav-right">
              <nav className="nav-links" aria-label="Main navigation">
                <NavLink to="/" end>
                  Check
                </NavLink>
                <NavLink to="/directory">Directory</NavLink>
                <NavLink to="/queue">Review queue</NavLink>
                <NavLink to="/admin">Admin</NavLink>
              </nav>
              <button
                className="theme-toggle"
                type="button"
                aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
                title={theme === "light" ? "Dark theme" : "Light theme"}
                onClick={() => setTheme((current) => (current === "light" ? "dark" : "light"))}
              >
                {theme === "light" ? <Moon size={17} /> : <Sun size={17} />}
              </button>
            </div>
          </div>
        </header>

        <main className="page-wrap">
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/receipt/:id" element={<ReceiptPage />} />
            <Route path="/directory" element={<DirectoryPage />} />
            <Route path="/queue" element={<QueuePage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route path="*" element={<HomePage />} />
          </Routes>
        </main>

        <footer className="site-footer">
          <div className="footer-inner">
            <span>SourceCheck · Deterministic permission receipts, no AI in approvals.</span>
            <div className="footer-links">
              <a href="/api/policy" target="_blank" rel="noreferrer">
                Policy JSON
              </a>
              <a href="/api/health" target="_blank" rel="noreferrer">
                API status
              </a>
            </div>
          </div>
        </footer>
      </div>
    </BrowserRouter>
  );
}
