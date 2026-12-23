import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { api, errorText, getStoredUserId, storeUserId, type MyActionItem, type User } from "./api";
import UploadPage from "./pages/UploadPage";
import MeetingPage from "./pages/MeetingPage";
import CalendarPage from "./pages/CalendarPage";
import { ApprovalsPage, MeetingsPage } from "./pages/ListPages";
import type { Viewer } from "./viewer";
import "@fontsource/ibm-plex-sans-thai/500.css";
import "@fontsource/ibm-plex-sans-thai/600.css";
import "@fontsource/ibm-plex-sans-thai/700.css";
import "@fontsource/ibm-plex-sans-thai-looped/400.css";
import "@fontsource/ibm-plex-sans-thai-looped/500.css";
import "@fontsource/ibm-plex-sans-thai-looped/600.css";
import "./style.css";

function Layout() {
  const [users, setUsers] = useState<User[] | null>(null);
  const [userId, setUserId] = useState<number | null>(null);
  const [approvalCount, setApprovalCount] = useState(0);
  const [approvalsVersion, setApprovalsVersion] = useState(0);
  const [error, setError] = useState("");
  const location = useLocation();

  useEffect(() => {
    api<User[]>("/users")
      .then((list) => {
        setUsers(list);
        const stored = getStoredUserId();
        const id = list.some((u) => u.id === stored) ? stored : list[0]?.id;
        if (id) {
          storeUserId(id);
          setUserId(id);
        }
      })
      .catch((e) => setError(errorText(e)));
  }, []);

  useEffect(() => {
    if (!userId) return;
    api<MyActionItem[]>("/me/approvals")
      .then((rows) => setApprovalCount(rows.filter((r) => !r.approved).length))
      .catch(() => setApprovalCount(0));
  }, [userId, location.pathname, approvalsVersion]);

  useEffect(() => {
    const bump = () => setApprovalsVersion((v) => v + 1);
    window.addEventListener("approvals-changed", bump);
    return () => window.removeEventListener("approvals-changed", bump);
  }, []);

  function switchUser(id: number) {
    storeUserId(id);
    setUserId(id);
  }

  return (
    <>
      <header className="header">
        <NavLink to="/" end className="brand">
          สรุปประชุม
        </NavLink>
        <nav className="nav" aria-label="เมนูหลัก">
          <NavLink to="/upload">
            อัปโหลด
          </NavLink>
          <NavLink to="/approvals">
            รออนุมัติ
            {approvalCount > 0 && (
              <span className="nav-count" aria-label={`${approvalCount} รายการ`}>
                {approvalCount}
              </span>
            )}
          </NavLink>
        </nav>
        <div className="header-tools">
          <NavLink to="/calendar" className="cal-link">
            ปฏิทินการประชุม
          </NavLink>
          {users && userId && (
            <label>
              ดูในฐานะ
              <select value={userId} onChange={(e) => switchUser(Number(e.target.value))}>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name} ({u.role})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </header>
      {error && (
        <div className="page">
          <p className="error">{error}</p>
        </div>
      )}
      {users && !userId && (
        <div className="page">
          <p className="error">ยังไม่มีผู้ใช้ในระบบ</p>
        </div>
      )}
      {users && userId && <Outlet key={userId} context={{ users, userId } satisfies Viewer} />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<MeetingsPage />} />
          <Route path="upload" element={<UploadPage />} />
          <Route path="meetings/:id" element={<MeetingPage />} />
          <Route path="calendar" element={<CalendarPage />} />
          <Route path="my-work" element={<Navigate to="/" replace />} />
          <Route path="approvals" element={<ApprovalsPage />} />
          <Route path="*" element={<div className="page"><p className="error">ไม่พบหน้านี้</p></div>} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
