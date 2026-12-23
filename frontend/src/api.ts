export type User = { id: number; name: string; role: string };

export type ActionItem = {
  id: number;
  meeting_id: number;
  task: string;
  detail: string;
  owner_id: number | null;
  owner_is_all: boolean;
  owner_name_raw: string;
  deadline: string | null;
  deadline_text: string;
  approver_id: number | null;
  status: "draft" | "confirmed";
  edited_by_human: boolean;
  done: boolean;
  approved: boolean;
};

export type MeetingSummary = {
  id: number;
  title: string;
  meeting_date: string;
  status: "processing" | "ready" | "failed";
  processing_seconds: number | null;
  created_at: string;
};

export type MeetingDetail = MeetingSummary & {
  summary: string | null;
  error: string | null;
  topic_details: string[] | null;
  attendees: User[];
  action_items: ActionItem[];
};

export type MyActionItem = ActionItem & { meeting_title: string; meeting_date: string };

export type ItemFields = Pick<
  ActionItem,
  "task" | "owner_id" | "owner_is_all" | "deadline" | "deadline_text" | "approver_id"
>;

const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8010";
const USER_KEY = "userId";

export const getStoredUserId = () => Number(localStorage.getItem(USER_KEY)) || null;
export const storeUserId = (id: number) => localStorage.setItem(USER_KEY, String(id));

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail = "",
  ) {
    super(`HTTP ${status}`);
  }
}

/** ข้อความไทยจาก HTTPException ของ backend ถ้ามี (422 ของ FastAPI เองเป็น array จึงข้าม) */
async function detailOf(res: Response): Promise<string> {
  try {
    const body = await res.json();
    return typeof body?.detail === "string" ? body.detail : "";
  } catch {
    return "";
  }
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const userId = getStoredUserId();
  if (userId) headers["X-User-Id"] = String(userId);
  let body: BodyInit | undefined;
  if (init.body instanceof FormData) body = init.body;
  else if (init.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.body);
  }
  const res = await fetch(BASE + path, { method: init.method ?? "GET", headers, body });
  if (!res.ok) throw new ApiError(res.status, await detailOf(res));
  return res.status === 204 ? (undefined as T) : res.json();
}

export function errorText(e: unknown): string {
  if (!(e instanceof ApiError)) return "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้";
  if (e.detail) return e.detail;
  switch (e.status) {
    case 401:
      return "ไม่พบผู้ใช้ที่เลือก กรุณาเลือกผู้ใช้ใหม่";
    case 404:
      return "ไม่พบข้อมูล หรือคุณไม่มีสิทธิ์ดู";
    case 409:
      return "รายการนี้ยืนยันแล้วหรือสถานะเปลี่ยนไปแล้ว แก้ไขไม่ได้";
    case 422:
      return "ข้อมูลไม่ถูกต้อง กรุณาตรวจสอบอีกครั้ง";
    default:
      return `เกิดข้อผิดพลาด (รหัส ${e.status})`;
  }
}

export function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function thaiDate(iso: string | null): string {
  if (!iso) return "-";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("th-TH", { day: "numeric", month: "short", year: "numeric" });
}

export function userName(users: User[], id: number | null): string {
  return users.find((u) => u.id === id)?.name ?? "-";
}
