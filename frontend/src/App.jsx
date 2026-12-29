import React, { useEffect, useState } from "react";
import { BrowserRouter, Link, NavLink, Route, Routes } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import HomePage from "./pages/HomePage.jsx";
import ReceiptPage from "./pages/ReceiptPage.jsx";
import DirectoryPage from "./pages/DirectoryPage.jsx";
import AdminPage from "./pages/AdminPage.jsx";

export default function App() {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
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
            <nav className="nav-links" aria-label="Main navigation">
              <NavLink to="/" end>
                Check
              </NavLink>
              <NavLink to="/directory">Directory</NavLink>
              <NavLink to="/admin">Admin</NavLink>
            </nav>
          </div>
        </header>

        <main className="page-wrap">
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/receipt/:id" element={<ReceiptPage />} />
            <Route path="/directory" element={<DirectoryPage />} />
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
