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

const ATTENDEE_PREFIX = "ผู้เข้าประชุม:";

/** ชื่อผู้เข้าประชุมจากหัวไฟล์ กฎเดียวกับ attendees_from_transcript ใน backend/app/extract.py */
function attendeesFromTranscript(text: string): string[] {
  const line = text.split("\n").find((l) => l.startsWith(ATTENDEE_PREFIX));
  if (!line) return [];
  return line
    .slice(ATTENDEE_PREFIX.length)
    .split(",")
    .map((n) => n.replace(/\(.*?\)/g, "").trim())
    .filter(Boolean);
}

const normalizeName = (name: string) => name.replace(/คุณ/g, "").replace(/\s/g, "").trim();

export default function UploadPage() {
  const { users } = useViewer();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(todayIso());
  const [names, setNames] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const known = new Map(users.map((u) => [normalizeName(u.name), u]));
  const matchedCount = names?.filter((n) => known.has(normalizeName(n))).length ?? 0;
  const noAttendees = names !== null && matchedCount === 0;

  async function pickFile(picked: File | null) {
    setFile(picked);
    setNames(null);
    setError("");
    if (!picked) return;
    const text = await picked.text();
    setNames(attendeesFromTranscript(text));
    const firstLine = text.split("\n")[0]?.trim() ?? "";
    if (!title.trim() && firstLine) setTitle(firstLine.slice(0, 200));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return setError("กรุณาเลือกไฟล์บันทึกการประชุม (.txt)");
    if (noAttendees) return;
    const form = new FormData();
    form.append("file", file);
    form.append("title", title);
    form.append("meeting_date", date);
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
                onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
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
        {names !== null && (
          <div className="group">
            <div className="label">ผู้เข้าประชุม (อ่านจากไฟล์)</div>
            {names.length > 0 && (
              <div className="chips">
                {names.map((name, i) => {
                  const user = known.get(normalizeName(name));
                  return (
                    <span key={`${name}-${i}`} className={user ? "chip" : "chip unknown"}>
                      {name}
                      {user ? ` · ${user.role}` : " · ไม่มีในระบบ"}
                    </span>
                  );
                })}
              </div>
            )}
            <p className={noAttendees ? "error" : "small"}>
              {noAttendees
                ? "ไฟล์นี้ไม่มีรายชื่อผู้บริหารที่ระบบรู้จัก ต้องมีบรรทัดขึ้นต้นว่า \u201cผู้เข้าประชุม:\u201d แล้วตามด้วยชื่อ เช่น ผู้เข้าประชุม: คุณอนันต์ (CEO), คุณวิภา (CFO)"
                : `ตรงกับผู้บริหารในระบบ ${matchedCount} คน ระบบจะใช้รายชื่อนี้เป็นผู้เข้าประชุม`}
            </p>
          </div>
        )}
        {error && <p className="error">{error}</p>}
        <button type="submit" className="btn" disabled={busy || noAttendees}>
          {busy ? "กำลังอัปโหลด..." : "เริ่มสรุป"}
        </button>
      </form>
    </div>
  );
}
