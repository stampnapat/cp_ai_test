import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, errorText, thaiDate, todayIso, userName, type MeetingSummary, type MyActionItem, type User } from "../api";
import { useViewer } from "../viewer";
import ApprovalCard from "./ApprovalCard";
import { shortTitle } from "./CalendarPage";

function useItems(path: string) {
  const [items, setItems] = useState<MyActionItem[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<MyActionItem[]>(path)
      .then(setItems)
      .catch((e) => setError(errorText(e)));
  }, [path]);
  return { items, setItems, error, setError };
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

type Props = {
  title: string;
  path: string;
  empty: (name: string) => ReactNode;
  note: (item: MyActionItem, users: User[]) => string;
  approval?: boolean;
  footer?: (items: MyActionItem[]) => ReactNode;
};

function TaskListPage({ title, path, empty, note, approval, footer }: Props) {
  const { users, userId } = useViewer();
  const { items, setItems, error, setError } = useItems(path);
  const approve = (id: number, approved: boolean) =>
    api<MyActionItem>(`/action-items/${id}/approved`, { method: "PUT", body: { approved } })
      .then(() => {
        setItems((list) => list && list.map((i) => (i.id === id ? { ...i, approved } : i)));
        setError("");
        window.dispatchEvent(new Event("approvals-changed"));
      })
      .catch((e) => setError(errorText(e)));
  const today = todayIso();
  const name = userName(users, userId);
  return (
    <div className="page">
      <div className="page-head inline">
        <h1>{title}</h1>
        <p aria-live="polite" className="muted">
          {name}
          {items && (approval ? ` · รออนุมัติ ${items.filter((i) => !i.approved).length} จาก ${items.length} เรื่อง` : ` · ${items.length} รายการ`)}
        </p>
      </div>
      {error && <p className="error">{error}</p>}
      {!error && !items && <p className="muted">กำลังโหลด...</p>}
      {items && items.length === 0 && <div className="empty">{empty(name)}</div>}
      {approval && items && items.length > 0 && (
        <ul className="task-list">
          {[...items]
            .sort((a, b) => Number(a.approved) - Number(b.approved))
            .map((item) => (
              <ApprovalCard
                key={item.id}
                title={item.task}
                meta={`${note(item, users)} · กำหนด ${whenText(item, today).day}`}
                detail={item.detail}
                approved={item.approved}
                canApprove
                onApprove={(v) => approve(item.id, v)}
                extra={
                  <Link className="go" to={`/meetings/${item.meeting_id}`}>
                    ดูการประชุม {shortDate(item.meeting_date)}
                  </Link>
                }
              />
            ))}
        </ul>
      )}
      {!approval && items && items.length > 0 && (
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
      {items && footer?.(items)}
    </div>
  );
}

function SwitchHint() {
  return (
    <p className="small">
      อยากดูของผู้บริหารคนอื่น เปลี่ยนช่อง &ldquo;ดูในฐานะ&rdquo; ที่มุมขวาบนได้เลย
    </p>
  );
}

/** ทุกการประชุมที่สรุปแล้ว รวมถึงครั้งที่ผู้ดูไม่มีงาน */
function MeetingList({ items }: { items: MyActionItem[] }) {
  const [meetings, setMeetings] = useState<MeetingSummary[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api<MeetingSummary[]>("/meetings")
      .then((list) => setMeetings(list.filter((m) => m.status === "ready")))
      .catch((e) => setError(errorText(e)));
  }, []);
  if (error) return <p className="error">{error}</p>;
  if (meetings.length === 0) return null;
  return (
    <section className="approvals-block">
      <h2>การประชุมที่สรุปแล้ว</h2>
      <ul className="task-list">
        {meetings.map((m) => {
          const mine = items.filter((i) => i.meeting_id === m.id).length;
          return (
            <li key={m.id} className="card task-card">
              <div className="what">
                <div className="title">{shortTitle(m.title)}</div>
                <div className="note">
                  {thaiDate(m.meeting_date)} · {mine ? `งานของคุณ ${mine} รายการ` : "ไม่มีงานของคุณ"}
                </div>
              </div>
              <Link className="go" to={`/meetings/${m.id}`}>
                ดูสรุป
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function MyWorkPage() {
  return (
    <TaskListPage
      title="งานของฉัน"
      path="/me/action-items"
      footer={(items) => <MeetingList items={items} />}
      empty={(name) => (
        <>
          <p className="empty-head">ยังไม่มีงานของ{name}</p>
          <p>
            งานจะขึ้นที่นี่เมื่อ AI พบว่า{name}เป็นคนรับผิดชอบงานในที่ประชุม
            หรือเป็นงานที่สั่งให้ผู้เข้าประชุมทุกคนทำ
          </p>
          <SwitchHint />
        </>
      )}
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
      approval
      empty={(name) => (
        <>
          <p className="empty-head">ยังไม่มีเรื่องที่รอ{name}อนุมัติ</p>
          <p>
            รายการจะขึ้นที่นี่เมื่อ AI อ่านบันทึกประชุมแล้วพบว่ามีคนระบุให้{name}เป็นผู้อนุมัติงานนั้น
          </p>
          <ul className="empty-examples">
            <li>
              &ldquo;ทำใบเสนอราคามาให้ผมอนุมัติ&rdquo; ผู้อนุมัติคือคนที่พูดประโยคนี้
            </li>
            <li>&ldquo;คุณวิภาพิจารณาอนุมัติงบ&rdquo; ผู้อนุมัติคือคุณวิภา</li>
          </ul>
          <p>ถ้าในประชุมไม่มีประโยคแบบนี้ หน้านี้จะว่าง ซึ่งไม่ใช่ข้อผิดพลาด</p>
          <SwitchHint />
        </>
      )}
      note={(item, users) => `คนรับผิดชอบ: ${ownerText(item, users)}`}
    />
  );
}
