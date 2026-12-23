import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorText, thaiDate, todayIso, userName, type MyActionItem, type User } from "../api";
import { useViewer } from "../viewer";

function useItems(path: string) {
  const [items, setItems] = useState<MyActionItem[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<MyActionItem[]>(path)
      .then(setItems)
      .catch((e) => setError(errorText(e)));
  }, [path]);
  return { items, error };
}

const DAY_MS = 86_400_000;
const shortDate = (iso: string) => thaiDate(iso).replace(/\s*\d{4}$/, "");

function whenText(item: MyActionItem, today: string) {
  if (!item.deadline) return { day: "ไม่ระบุวัน", gap: item.deadline_text, late: false };
  const gap = Math.round((Date.parse(item.deadline) - Date.parse(today)) / DAY_MS);
  return {
    day: shortDate(item.deadline),
    late: gap < 0,
    gap: gap < 0 ? `เลยกำหนด ${-gap} วัน` : gap === 0 ? "ครบกำหนดวันนี้" : `อีก ${gap} วัน`,
  };
}

function ownerText(item: MyActionItem, users: User[]) {
  if (item.owner_is_all) return "ทุกคน";
  if (item.owner_id) return userName(users, item.owner_id);
  return item.owner_name_raw || "ยังไม่ระบุคน";
}

type Props = { title: string; path: string; empty: string; note: (item: MyActionItem, users: User[]) => string };

function TaskListPage({ title, path, empty, note }: Props) {
  const { users, userId } = useViewer();
  const { items, error } = useItems(path);
  const today = todayIso();
  return (
    <div className="page">
      <div className="page-head inline">
        <h1>{title}</h1>
        <p aria-live="polite" className="muted">
          {userName(users, userId)}
          {items && ` · ${items.length} รายการ`}
        </p>
      </div>
      {error && <p className="error">{error}</p>}
      {!error && !items && <p className="muted">กำลังโหลด...</p>}
      {items && items.length === 0 && <p className="empty">{empty}</p>}
      {items && items.length > 0 && (
        <ul className="task-list">
          {items.map((item) => {
            const w = whenText(item, today);
            return (
              <li key={item.id} className="card task-card">
                <div className={w.late ? "when late" : "when"}>
                  <div className="day">{w.day}</div>
                  <div className="gap">{w.gap}</div>
                </div>
                <div className="what">
                  <div className="title">{item.task}</div>
                  <div className="note">
                    {note(item, users)}
                    {item.status === "confirmed" ? " · ยืนยันแล้ว" : " · ร่าง"}
                  </div>
                </div>
                <Link className="go" to={`/meetings/${item.meeting_id}`}>
                  ดูการประชุม {shortDate(item.meeting_date)}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

export function MyWorkPage() {
  return (
    <TaskListPage
      title="งานของฉัน"
      path="/me/action-items"
      empty="ยังไม่มีงานที่คุณต้องทำ"
      note={(item, users) =>
        item.owner_is_all
          ? "งานของผู้เข้าประชุมทุกคน"
          : item.approver_id
            ? `ผู้อนุมัติ: ${userName(users, item.approver_id)}`
            : item.meeting_title
      }
    />
  );
}

export function ApprovalsPage() {
  return (
    <TaskListPage
      title="รออนุมัติ"
      path="/me/approvals"
      empty="ไม่มีเรื่องที่รอคุณอนุมัติ"
      note={(item, users) => `คนรับผิดชอบ: ${ownerText(item, users)}`}
    />
  );
}
