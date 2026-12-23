import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, errorText, thaiDate, userName, type ActionItem, type MeetingDetail } from "../api";
import { useViewer } from "../viewer";
import ApprovalCard from "./ApprovalCard";

export default function MeetingPage() {
  const { id } = useParams();
  return <Meeting key={id} id={id!} />;
}

function Meeting({ id }: { id: string }) {
  const { users, userId } = useViewer();
  const [detail, setDetail] = useState<MeetingDetail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [opened, setOpened] = useState<number[]>([]);
  const [openTopics, setOpenTopics] = useState<number[]>([]);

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
  const approvalItems = items.filter((i) => i.approver_id);
  // ไม่ใช่ผู้อนุมัติเอง: เปิดอ่านแล้วถือว่าเรียบร้อย (จำไว้ในเครื่อง แยกตามผู้ดู)
  const seenKey = (i: ActionItem) => `seen:${userId}:${i.id}`;
  const isSeen = (i: ActionItem) => i.approver_id !== userId && (opened.includes(i.id) || localStorage.getItem(seenKey(i)) === "1");
  const markSeen = (i: ActionItem) => {
    if (i.approver_id === userId) return;
    localStorage.setItem(seenKey(i), "1");
    setOpened((ids) => [...ids, i.id]);
  };
  const setItems = (f: (items: ActionItem[]) => ActionItem[]) =>
    setDetail((d) => (d ? { ...d, action_items: f(d.action_items) } : d));

  const approve = (item: ActionItem, approved: boolean) =>
    act(async () => {
      const saved = await api<ActionItem>(`/action-items/${item.id}/approved`, { method: "PUT", body: { approved } });
      setItems((list) => list.map((i) => (i.id === saved.id ? saved : i)));
      window.dispatchEvent(new Event("approvals-changed"));
    });

  const toggleTopic = (n: number) =>
    setOpenTopics((list) => (list.includes(n) ? list.filter((x) => x !== n) : [...list, n]));

  const retry = () =>
    act(async () => {
      setDetail(await api<MeetingDetail>(`/meetings/${id}/retry`, { method: "POST" }));
    });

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
          <section className="card">
            <div className="items-head">
              <h2>หัวข้อการประชุม</h2>
              <div className="progress" aria-live="polite">
                งานเสร็จแล้ว <strong>{approvalItems.filter((i) => i.approved || isSeen(i)).length}/{approvalItems.length}</strong>
              </div>
            </div>
            <ol className="topics">
              {(detail.summary ?? "")
                .split("\n")
                .map((line) => line.replace(/^\s*-\s*/, "").trim())
                .filter(Boolean)
                .map((line, i) => (
                  <li key={i}>
                    <button type="button" className="task-toggle" aria-expanded={openTopics.includes(i)} onClick={() => toggleTopic(i)}>
                      <span aria-hidden="true">{openTopics.includes(i) ? "▾" : "▸"}</span>
                      {line}
                    </button>
                    {openTopics.includes(i) && (
                      <div className="approval-detail">{detail.topic_details?.[i] || "ไม่มีรายละเอียดเพิ่มเติม"}</div>
                    )}
                  </li>
                ))}
            </ol>
          </section>

          <section className="approvals-block">
            <h2>หัวข้อที่ต้องอนุมัติ</h2>
            {approvalItems.length > 0 ? (
              <ul className="task-list">
                {approvalItems.map((item) => (
                    <ApprovalCard
                      key={item.id}
                      title={item.task}
                      meta={`ผู้อนุมัติ: ${userName(users, item.approver_id)}`}
                      detail={item.detail}
                      seen={isSeen(item)}
                      onOpen={() => markSeen(item)}
                      approved={item.approved}
                      canApprove={item.approver_id === userId && !busy}
                      onApprove={(v) => approve(item, v)}
                    />
                  ))}
              </ul>
            ) : (
              <p className="muted">การประชุมนี้ไม่มีเรื่องที่ต้องอนุมัติ</p>
            )}
          </section>
        </>
      )}
    </div>
  );
}
