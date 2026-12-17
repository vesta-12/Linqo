import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./layouts/AppShell";
import Links from "./pages/Links";
import Analytics from "./pages/Analytics";
import Reports from "./pages/Reports";
import System from "./pages/System";
import { ToastProvider } from "./components/ui";
export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<Navigate to="/links" replace />} />
            <Route path="links" element={<Links />} />
            <Route path="analytics" element={<Analytics />} />
            <Route path="reports" element={<Reports />} />
            <Route path="system" element={<System />} />
            <Route path="*" element={<Navigate to="/links" replace />} />
          </Route>
        </Routes>
      </ToastProvider>
    </BrowserRouter>
  );
}
