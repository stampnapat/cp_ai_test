import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorText, todayIso, type MeetingSummary } from "../api";

const DAY_NAMES = ["อา.", "จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส."];

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** ตัดชื่อบริษัทออกจากป้าย ให้เหลือส่วนที่บอกว่าเป็นประชุมเรื่องอะไร */
export const shortTitle = (title: string) =>
  title.replace(/\s*บริษัท.*?จำกัด(\s*\(บริษัทสมมติ\))?/, "").trim() || title;

export default function CalendarPage() {
  const today = todayIso();
  const thisMonth = () => new Date(Number(today.slice(0, 4)), Number(today.slice(5, 7)) - 1, 1);
  const [month, setMonth] = useState(thisMonth);
  const [meetings, setMeetings] = useState<MeetingSummary[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<MeetingSummary[]>("/meetings")
      .then(setMeetings)
      .catch((e) => setError(errorText(e)));
  }, []);

  const y = month.getFullYear();
  const m = month.getMonth();
  const lead = month.getDay();
  const cells = Math.ceil((lead + new Date(y, m + 1, 0).getDate()) / 7) * 7;
  const days = Array.from({ length: cells }, (_, i) => new Date(y, m, i - lead + 1));

  return (
    <div className="page">
      <div className="cal-head">
        <h1>{month.toLocaleDateString("th-TH", { month: "long", year: "numeric" })}</h1>
        <div className="cal-nav">
          <button type="button" className="link-btn" aria-label="เดือนก่อนหน้า" onClick={() => setMonth(new Date(y, m - 1, 1))}>
            ‹
          </button>
          <button type="button" className="link-btn" onClick={() => setMonth(thisMonth())}>
            วันนี้
          </button>
          <button type="button" className="link-btn" aria-label="เดือนถัดไป" onClick={() => setMonth(new Date(y, m + 1, 1))}>
            ›
          </button>
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="card cal-scroll">
        <div className="cal">
          {DAY_NAMES.map((n) => (
            <div key={n} className="cal-dayname">
              {n}
            </div>
          ))}
          {days.map((d) => {
            const key = iso(d);
            return (
              <div key={key} className={d.getMonth() === m ? "cal-cell" : "cal-cell outside"}>
                <div className={key === today ? "cal-date today" : "cal-date"}>{d.getDate()}</div>
                {meetings
                  .filter((x) => x.meeting_date === key)
                  .map((x) => (
                    <Link key={x.id} to={`/meetings/${x.id}`} className="cal-label" title={x.title}>
                      {shortTitle(x.title).replace(/^การประชุม/, "")}
                    </Link>
                  ))}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
