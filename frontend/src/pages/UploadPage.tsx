import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorText, todayIso, type MeetingDetail } from "../api";
import { useViewer } from "../viewer";

function FileIcon() {
  return (
    <svg aria-hidden="true" width="40" height="40" viewBox="0 0 40 40" fill="none" stroke="#CF122D" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round">
      <path d="M10 4h14l8 8v24H10z" />
      <path d="M24 4v8h8M15 20h12M15 25h12M15 30h7" />
    </svg>
  );
}

export default function UploadPage() {
  const { users } = useViewer();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(todayIso());
  const [attendees, setAttendees] = useState<number[]>(() => users.map((u) => u.id));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function toggle(id: number) {
    setAttendees((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return setError("กรุณาเลือกไฟล์บันทึกการประชุม (.txt)");
    if (attendees.length === 0) return;
    const form = new FormData();
    form.append("file", file);
    form.append("title", title);
    form.append("meeting_date", date);
    attendees.forEach((id) => form.append("attendee_ids", String(id)));
    setBusy(true);
    setError("");
    try {
      const meeting = await api<MeetingDetail>("/meetings", { method: "POST", body: form });
      navigate(`/meetings/${meeting.id}`);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <div className="upload">
      <div className="upload-intro">
        <h1>อัปโหลดบันทึกการประชุม</h1>
        <p className="lead">ระบบจะสรุปประเด็นและดึงงานที่ต้องทำต่อออกมา ให้คุณตรวจและแก้ก่อนยืนยัน</p>
        <p className="pitch">ข้อมูลไม่ออกนอกองค์กร เพราะ AI รันบนเครื่องเราเอง</p>
      </div>
      <form className="card upload-form" onSubmit={submit}>
        <div className="group">
          <div className="label">ไฟล์บันทึกการประชุม (.txt)</div>
          <div className="drop">
            <FileIcon />
            <div className="name">
              <div>{file ? file.name : "ยังไม่ได้เลือกไฟล์"}</div>
              <div className="small">{file ? "เลือกไฟล์แล้ว" : "รองรับไฟล์ข้อความ UTF-8"}</div>
            </div>
            <label className="pick">
              {file ? "เปลี่ยนไฟล์" : "เลือกไฟล์"}
              <input
                type="file"
                accept=".txt,text/plain"
                aria-label="ไฟล์บันทึกการประชุม (.txt)"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </label>
          </div>
        </div>
        <div className="row2">
          <div className="group">
            <label htmlFor="title">ชื่อการประชุม</label>
            <input
              id="title"
              className="field"
              value={title}
              required
              onChange={(e) => setTitle(e.target.value)}
              placeholder="เช่น ประชุมผู้บริหารประจำเดือนธันวาคม"
            />
          </div>
          <div className="group">
            <label htmlFor="date">วันที่ประชุม</label>
            <input id="date" className="field" type="date" value={date} required onChange={(e) => setDate(e.target.value)} />
          </div>
        </div>
        <fieldset>
          <legend>ผู้เข้าประชุม</legend>
          <div className="checks">
            {users.map((u) => (
              <label key={u.id}>
                <input type="checkbox" checked={attendees.includes(u.id)} onChange={() => toggle(u.id)} />
                {u.name} ({u.role})
              </label>
            ))}
          </div>
        </fieldset>
        {attendees.length === 0 && <p className="error">กรุณาเลือกผู้เข้าประชุมอย่างน้อย 1 คน</p>}
        {error && <p className="error">{error}</p>}
        <button type="submit" className="btn" disabled={busy || attendees.length === 0}>
          {busy ? "กำลังอัปโหลด..." : "เริ่มสรุป"}
        </button>
      </form>
    </div>
  );
}
