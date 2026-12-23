import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, errorText, thaiDate, userName, type MeetingSummary, type MyActionItem, type User } from "../api";
import { useViewer } from "../viewer";
import ApprovalCard from "./ApprovalCard";
import { shortTitle } from "./CalendarPage";

function useList<T>(path: string) {
  const [items, setItems] = useState<T[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<T[]>(path)
      .then(setItems)
      .catch((e) => setError(errorText(e)));
  }, [path]);
  return { items, setItems, error, setError };
}

const longDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("th-TH", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

/** ค้นได้ทั้งข้อความ และวันที่แบบย่อ (23 ธ.ค.) หรือแบบเต็ม (23 ธันวาคม) */
function matches(query: string, date: string, ...texts: string[]) {
  const haystack = [...texts, thaiDate(date), longDate(date)].join(" ").toLowerCase();
  return query.toLowerCase().split(/\s+/).every((word) => haystack.includes(word));
}

/** จัดกลุ่มตามวันประชุม วันล่าสุดอยู่บนสุด */
function byDate<T extends { meeting_date: string }>(rows: T[]): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const row of [...rows].sort((a, b) => b.meeting_date.localeCompare(a.meeting_date))) {
    const group = groups.get(row.meeting_date);
    if (group) group.push(row);
    else groups.set(row.meeting_date, [row]);
  }
  return [...groups];
}

function DateGroups<T extends { meeting_date: string }>({ rows, children }: { rows: T[]; children: (row: T) => ReactNode }) {
  if (rows.length === 0) return <p className="muted">ไม่พบรายการที่ค้นหา</p>;
  return (
    <>
      {byDate(rows).map(([date, group]) => (
        <section key={date} className="date-group">
          <h2 className="date-banner">{longDate(date)}</h2>
          <ul className="task-list">{group.map(children)}</ul>
        </section>
      ))}
    </>
  );
}

type ShellProps = {
  title: string;
  summary: string;
  loading: boolean;
  error: string;
  empty: ReactNode;
  count: number;
  query: string;
  onQuery: (query: string) => void;
  children: ReactNode;
};

function ListShell({ title, summary, loading, error, empty, count, query, onQuery, children }: ShellProps) {
  const { users, userId } = useViewer();
  return (
    <div className="page">
      <div className="page-head inline">
        <h1>{title}</h1>
        <p aria-live="polite" className="muted">
          {userName(users, userId)}
          {!loading && ` · ${summary}`}
        </p>
      </div>
      {error && <p className="error">{error}</p>}
      {!error && loading && <p className="muted">กำลังโหลด...</p>}
      {!loading && count === 0 && <div className="empty">{empty}</div>}
      {count > 0 && (
        <>
          <input
            type="search"
            className="field search"
            placeholder="ค้นหาหัวข้อหรือวันที่"
            aria-label="ค้นหา"
            value={query}
            onChange={(e) => onQuery(e.target.value)}
          />
          {children}
        </>
      )}
    </div>
  );
}

function ownerText(item: MyActionItem, users: User[]) {
  if (item.owner_is_all) return "ทุกคน";
  if (item.owner_id) return userName(users, item.owner_id);
  return item.owner_name_raw || "ยังไม่ระบุคน";
}

const shortDate = (iso: string) => thaiDate(iso).replace(/\s*\d{4}$/, "");

function SwitchHint() {
  return (
    <p className="small">
      อยากดูของผู้บริหารคนอื่น เปลี่ยนช่อง &ldquo;ดูในฐานะ&rdquo; ที่มุมขวาบนได้เลย
    </p>
  );
}

/** ทุกการประชุมที่สรุปแล้ว รวมถึงครั้งที่ผู้ดูไม่มีงาน */
export function MeetingsPage() {
  const { users, userId } = useViewer();
  const meetings = useList<MeetingSummary>("/meetings");
  const mine = useList<MyActionItem>("/me/action-items");
  const [query, setQuery] = useState("");
  const ready = (meetings.items ?? [])
    .filter((m) => m.status === "ready")
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  return (
    <ListShell
      title="สรุปการประชุม"
      summary={`${ready.length} การประชุม`}
      loading={!meetings.items || !mine.items}
      error={meetings.error || mine.error}
      count={ready.length}
      query={query}
      onQuery={setQuery}
      empty={
        <>
          <p className="empty-head">ยังไม่มีสรุปการประชุมของ{userName(users, userId)}</p>
          <p>สรุปจะขึ้นที่นี่เมื่ออัปโหลดบันทึกประชุมแล้ว AI สรุปเสร็จ</p>
          <SwitchHint />
        </>
      }
    >
      <DateGroups rows={ready.filter((m) => matches(query, m.meeting_date, m.title))}>
        {(m) => {
          const count = mine.items?.filter((i) => i.meeting_id === m.id).length;
          return (
            <li key={m.id} className="card task-card">
              <div className="what">
                <div className="title">{shortTitle(m.title)}</div>
                <div className="note">{count ? `งานของคุณ ${count} รายการ` : "ไม่มีงานของคุณ"}</div>
              </div>
              <Link className="go" to={`/meetings/${m.id}`}>
                ดูสรุป
              </Link>
            </li>
          );
        }}
      </DateGroups>
    </ListShell>
  );
}

export function ApprovalsPage() {
  const { users, userId } = useViewer();
  const { items, setItems, error, setError } = useList<MyActionItem>("/me/approvals");
  const [query, setQuery] = useState("");
  const name = userName(users, userId);
  const approve = (id: number, approved: boolean) =>
    api<MyActionItem>(`/action-items/${id}/approved`, { method: "PUT", body: { approved } })
      .then(() => {
        setItems((list) => list && list.map((i) => (i.id === id ? { ...i, approved } : i)));
        setError("");
        window.dispatchEvent(new Event("approvals-changed"));
      })
      .catch((e) => setError(errorText(e)));
  const all = items ?? [];
  // ในวันเดียวกัน เรื่องที่ยังรออนุมัติอยู่ก่อน
  const found = all
    .filter((i) => matches(query, i.meeting_date, i.task, i.detail, i.meeting_title, ownerText(i, users)))
    .sort((a, b) => Number(a.approved) - Number(b.approved) || b.id - a.id);
  return (
    <ListShell
      title="รออนุมัติ"
      summary={`รออนุมัติ ${all.filter((i) => !i.approved).length} จาก ${all.length} เรื่อง`}
      loading={!items}
      error={error}
      count={all.length}
      query={query}
      onQuery={setQuery}
      empty={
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
      }
    >
      <DateGroups rows={found}>
        {(item) => (
          <ApprovalCard
            key={item.id}
            title={item.task}
            meta={`คนรับผิดชอบ: ${ownerText(item, users)} · กำหนด ${item.deadline ? shortDate(item.deadline) : "ไม่ระบุวัน"}`}
            detail={item.detail}
            approved={item.approved}
            canApprove
            onApprove={(v) => approve(item.id, v)}
            extra={
              <Link className="go" to={`/meetings/${item.meeting_id}`}>
                ดูการประชุม
              </Link>
            }
          />
        )}
      </DateGroups>
    </ListShell>
  );
}
