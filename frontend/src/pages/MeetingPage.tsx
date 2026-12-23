import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useParams } from "react-router-dom";
import { api, errorText, thaiDate, userName, type ActionItem, type ItemFields, type MeetingDetail, type User } from "../api";
import { useViewer } from "../viewer";

const BLANK: ItemFields = {
  task: "",
  owner_id: null,
  owner_is_all: false,
  deadline: null,
  deadline_text: "",
  approver_id: null,
};

const fieldsOf = ({ task, owner_id, owner_is_all, deadline, deadline_text, approver_id }: ItemFields): ItemFields => ({
  task,
  owner_id,
  owner_is_all,
  deadline,
  deadline_text,
  approver_id,
});

const ownerValue = (f: ItemFields) => (f.owner_is_all ? "all" : f.owner_id ? String(f.owner_id) : "");

export function OwnerCell({ item, users }: { item: ActionItem; users: User[] }) {
  if (item.owner_is_all) return <div>ทุกคน</div>;
  if (item.owner_id) return <div>{userName(users, item.owner_id)}</div>;
  return (
    <>
      {item.owner_name_raw && item.owner_name_raw !== "ทุกคน" && <div>{item.owner_name_raw}</div>}
      <span className="badge warn">ยังไม่ระบุคน</span>
    </>
  );
}

export default function MeetingPage() {
  const { id } = useParams();
  return <Meeting key={id} id={id!} />;
}

/** แถวที่กำลังแก้: id ของ action item หรือ "new" สำหรับแถวที่เพิ่มใหม่ */
type Editing = { key: number | "new"; fields: ItemFields } | null;

function Meeting({ id }: { id: string }) {
  const { users, userId } = useViewer();
  const [detail, setDetail] = useState<MeetingDetail | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Editing>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () =>
      api<MeetingDetail>(`/meetings/${id}`)
        .then((d) => {
          setDetail(d);
          setError("");
        })
        .catch((e) => setError(errorText(e))),
    [id],
  );

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (detail?.status !== "processing") return;
    const t = setTimeout(load, 2000);
    return () => clearTimeout(t);
  }, [detail, load]);

  async function act(action: () => Promise<void>) {
    setBusy(true);
    try {
      await action();
      setError("");
    } catch (e) {
      setError(errorText(e));
      load();
    }
    setBusy(false);
  }

  if (!detail)
    return <div className="page">{error ? <p className="error">{error}</p> : <p className="muted">กำลังโหลด...</p>}</div>;

  const canEdit = detail.attendees.some((a) => a.id === userId);
  const items = detail.action_items;
  const drafts = items.filter((i) => i.status === "draft").length;
  const setItems = (f: (items: ActionItem[]) => ActionItem[]) =>
    setDetail((d) => (d ? { ...d, action_items: f(d.action_items) } : d));

  const save = () =>
    act(async () => {
      if (!editing) return;
      if (editing.key === "new") {
        const saved = await api<ActionItem>(`/meetings/${id}/action-items`, { method: "POST", body: editing.fields });
        setItems((list) => [...list, saved]);
      } else {
        const saved = await api<ActionItem>(`/action-items/${editing.key}`, { method: "PATCH", body: editing.fields });
        setItems((list) => list.map((i) => (i.id === saved.id ? saved : i)));
      }
      setEditing(null);
    });

  const remove = (item: ActionItem) =>
    act(async () => {
      await api(`/action-items/${item.id}`, { method: "DELETE" });
      setItems((list) => list.filter((i) => i.id !== item.id));
    });

  const confirmAll = () =>
    act(async () => {
      setDetail(await api<MeetingDetail>(`/meetings/${id}/confirm`, { method: "POST" }));
    });

  const retry = () =>
    act(async () => {
      setDetail(await api<MeetingDetail>(`/meetings/${id}/retry`, { method: "POST" }));
    });

  const statusLine =
    items.length === 0
      ? "ยังไม่มีงาน"
      : drafts
        ? `รอยืนยัน ${drafts} จาก ${items.length} งาน`
        : `ยืนยันครบทั้ง ${items.length} งานแล้ว`;

  return (
    <div className="page">
      <div className="page-head">
        <h1>{detail.title}</h1>
        <p className="muted">
          {thaiDate(detail.meeting_date)} · {detail.attendees.map((a) => a.name).join(" ")}
        </p>
      </div>
      {error && <p className="error">{error}</p>}

      {detail.status === "processing" && (
        <section role="status" className="status-box busy">
          <svg className="spin" aria-hidden="true" width="72" height="72" viewBox="0 0 72 72" fill="none" strokeWidth="7" strokeLinecap="round">
            <circle cx="36" cy="36" r="30" stroke="#EB939A" />
            <path d="M36 6a30 30 0 0 1 30 30" stroke="#F6C564" />
          </svg>
          <div className="grow">
            <h2>กำลังสรุปการประชุม</h2>
            <p>AI กำลังอ่านบันทึกบนเครื่องนี้ หน้าจะแสดงผลเองเมื่อเสร็จ</p>
          </div>
        </section>
      )}

      {detail.status === "failed" && (
        <section role="alert" className="status-box fail">
          <div className="grow">
            <h2>สรุปไม่สำเร็จ</h2>
            <p className="detail">{detail.error || "ไม่ทราบสาเหตุ"}</p>
            <p className="hint">ไฟล์ที่อัปโหลดยังอยู่ กดลองใหม่ได้โดยไม่ต้องอัปโหลดซ้ำ</p>
          </div>
          {canEdit && (
            <button type="button" className="btn" disabled={busy} onClick={retry}>
              ลองใหม่
            </button>
          )}
        </section>
      )}

      {detail.status === "ready" && (
        <>
          <div className="result-top">
            <div className="timer">
              <div className="lbl">สรุปเสร็จใน</div>
              <div className="num">
                <strong>{(detail.processing_seconds ?? 0).toFixed(1)}</strong>
                <span>วินาที</span>
              </div>
              <div className="sub">AI รันบนเครื่องนี้ ข้อมูลไม่ออกนอกองค์กร</div>
            </div>
            <section className="card summary">
              <h2>สรุปการประชุม</h2>
              <ul>
                {(detail.summary ?? "")
                  .split("\n")
                  .map((line) => line.replace(/^\s*-\s*/, "").trim())
                  .filter(Boolean)
                  .map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
              </ul>
            </section>
          </div>

          <section className="card">
            <div className="items-head">
              <div>
                <h2>งานที่ต้องทำต่อ</h2>
                <p aria-live="polite" className="muted">
                  {statusLine}
                </p>
              </div>
              {canEdit && drafts > 0 && editing === null && (
                <button type="button" className="btn accent" disabled={busy} onClick={confirmAll}>
                  ยืนยันทั้งหมด
                </button>
              )}
            </div>
            <div className="table-wrap">
              <table className="t">
                <thead>
                  <tr>
                    <th scope="col" style={{ width: "32%" }}>งาน</th>
                    <th scope="col" style={{ width: "15%" }}>คนรับผิดชอบ</th>
                    <th scope="col" style={{ width: "15%" }}>กำหนดส่ง</th>
                    <th scope="col" style={{ width: "14%" }}>ผู้อนุมัติ</th>
                    <th scope="col" style={{ width: "11%" }}>สถานะ</th>
                    <th scope="col" style={{ width: "13%" }}>จัดการ</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) =>
                    editing?.key === item.id ? (
                      <EditRow
                        key={item.id}
                        editing={editing}
                        meeting={detail}
                        busy={busy}
                        badges={<Badges item={item} />}
                        onChange={setEditing}
                        onSave={save}
                        onCancel={() => setEditing(null)}
                      />
                    ) : (
                      <ViewRow
                        key={item.id}
                        item={item}
                        users={users}
                        actions={
                          canEdit && item.status === "draft" && editing === null ? (
                            <div className="row-btns">
                              <button type="button" className="link-btn" disabled={busy} onClick={() => setEditing({ key: item.id, fields: fieldsOf(item) })}>
                                แก้ไข
                              </button>
                              <button type="button" className="link-btn danger" disabled={busy} onClick={() => remove(item)}>
                                ลบ
                              </button>
                            </div>
                          ) : null
                        }
                      />
                    ),
                  )}
                  {editing?.key === "new" && (
                    <EditRow
                      editing={editing}
                      meeting={detail}
                      busy={busy}
                      badges={<span className="badge human">แก้โดยคน</span>}
                      onChange={setEditing}
                      onSave={save}
                      onCancel={() => setEditing(null)}
                    />
                  )}
                  {items.length === 0 && editing === null && (
                    <tr>
                      <td colSpan={6} className="muted">
                        ไม่มีงานที่ต้องทำต่อ
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="items-foot">
              {canEdit ? (
                <button type="button" className="link-btn" disabled={editing !== null} onClick={() => setEditing({ key: "new", fields: BLANK })}>
                  + เพิ่มงานที่ AI ตกหล่น
                </button>
              ) : (
                <p className="muted">คุณดูได้อย่างเดียว เพราะไม่ได้เป็นผู้เข้าประชุมนี้</p>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function ViewRow({ item, users, actions }: { item: ActionItem; users: User[]; actions: ReactNode }) {
  return (
    <tr>
      <td>
        <div className="task">{item.task}</div>
      </td>
      <td>
        <OwnerCell item={item} users={users} />
      </td>
      <td>
        <div>{item.deadline ? thaiDate(item.deadline) : "ไม่ระบุวัน"}</div>
        {item.deadline_text && <div className="small">“{item.deadline_text}”</div>}
      </td>
      <td>{item.approver_id ? userName(users, item.approver_id) : "–"}</td>
      <td>
        <Badges item={item} />
      </td>
      <td>{actions}</td>
    </tr>
  );
}

type EditRowProps = {
  editing: NonNullable<Editing>;
  meeting: MeetingDetail;
  busy: boolean;
  badges: ReactNode;
  onChange: (e: Editing) => void;
  onSave: () => void;
  onCancel: () => void;
};

function EditRow({ editing, meeting, busy, badges, onChange, onSave, onCancel }: EditRowProps) {
  const f = editing.fields;
  const set = (patch: Partial<ItemFields>) => onChange({ ...editing, fields: { ...f, ...patch } });
  return (
    <tr>
      <td>
        <textarea className="field sm" aria-label="งาน" rows={2} value={f.task} placeholder="รายละเอียดงาน" autoFocus onChange={(e) => set({ task: e.target.value })} />
      </td>
      <td>
        <select
          className="field sm"
          aria-label="คนรับผิดชอบ"
          value={ownerValue(f)}
          onChange={(e) => {
            const v = e.target.value;
            set({ owner_is_all: v === "all", owner_id: v && v !== "all" ? Number(v) : null });
          }}
        >
          <option value="">ยังไม่ระบุคน</option>
          <option value="all">ทุกคน</option>
          {meeting.attendees.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </td>
      <td>
        <input className="field sm" type="date" aria-label="กำหนดส่ง" value={f.deadline ?? ""} onChange={(e) => set({ deadline: e.target.value || null })} />
        {f.deadline_text && <div className="small">“{f.deadline_text}”</div>}
      </td>
      <td>
        <select
          className="field sm"
          aria-label="ผู้อนุมัติ"
          value={f.approver_id ?? ""}
          onChange={(e) => set({ approver_id: e.target.value ? Number(e.target.value) : null })}
        >
          <option value="">ไม่มี</option>
          {meeting.attendees.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </td>
      <td>
        <div className="badges">{badges}</div>
      </td>
      <td>
        <div className="row-btns" style={{ margin: 0 }}>
          <button type="button" className="link-btn solid" disabled={busy || !f.task.trim()} onClick={onSave}>
            บันทึก
          </button>
          <button type="button" className="link-btn" disabled={busy} onClick={onCancel}>
            ยกเลิก
          </button>
        </div>
      </td>
    </tr>
  );
}

function Badges({ item }: { item: ActionItem }) {
  return (
    <div className="badges">
      {item.edited_by_human ? <span className="badge human">แก้โดยคน</span> : <span className="badge">AI ร่าง</span>}
      {item.status === "confirmed" && <span className="badge ok">ยืนยันแล้ว</span>}
    </div>
  );
}
