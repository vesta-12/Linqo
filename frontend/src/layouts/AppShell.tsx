import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Link2,
  ChartNoAxesCombined,
  FileText,
  Activity,
  Menu,
  X,
  ArrowUpRight,
} from "lucide-react";
import { IconButton } from "../components/ui";
const navigation = [
  { to: "/links", title: "Links", icon: Link2 },
  { to: "/analytics", title: "Analytics", icon: ChartNoAxesCombined },
  { to: "/reports", title: "Reports", icon: FileText },
  { to: "/system", title: "System", icon: Activity },
];
export default function AppShell() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement;
    document.querySelector<HTMLElement>(".sidebar .nav-item.active")?.focus();
    return () => previous?.focus();
  }, [open]);
  useEffect(() => {
    const fn = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", fn);
    return () => document.removeEventListener("keydown", fn);
  }, []);
  return (
    <>
      <a href="#workspace" className="skip-link">
        Skip to content
      </a>
      {open && (
        <button
          aria-label="Close navigation"
          className="nav-overlay"
          onClick={() => setOpen(false)}
        />
      )}
      <aside className={`sidebar ${open ? "is-open" : ""}`}>
        <NavLink className="brand" to="/links" aria-label="Linqo home">
          <span className="brand-mark">
            <Link2 size={20} />
          </span>
          linqo<span className="brand-period">.</span>
        </NavLink>
        <div className="workspace-label">Workspace</div>
        <nav aria-label="Main navigation">
          {navigation.map(({ to, title, icon: Icon }) => (
            <NavLink
              to={to}
              key={to}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                "nav-item " + (isActive ? "active" : "")
              }
            >
              <Icon size={17} />
              {title}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note">
            <Link2 size={16} />
            <span>
              Small links.
              <br />
              Big insights.
            </span>
          </div>
          <a
            href="https://github.com/vesta-12/Linqo"
            target="_blank"
            rel="noreferrer"
          >
            Project repository <ArrowUpRight size={13} />
          </a>
        </div>
      </aside>
      <div className="main-shell" inert={open}>
        <div className="topbar">
          <div className="breadcrumb">
            <span className="mobile-menu">
              <IconButton
                label={open ? "Close navigation" : "Open navigation"}
                onClick={() => setOpen((v) => !v)}
              >
                {open ? <X size={18} /> : <Menu size={18} />}
              </IconButton>
            </span>
            <span>Linqo</span>
            <span className="slash">/</span>
            <strong>
              {navigation.find((n) => location.pathname.startsWith(n.to))
                ?.title || "Workspace"}
            </strong>
          </div>
          <span className="topbar-label">Link management</span>
        </div>
        <main id="workspace" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </>
  );
}
