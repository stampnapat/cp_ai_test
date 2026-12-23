import { useState, type ReactNode } from "react";

type Props = {
  title: string;
  meta: string;
  detail: string;
  approved: boolean;
  canApprove: boolean;
  onApprove: (approved: boolean) => void;
  extra?: ReactNode;
  /** ผู้ดูไม่ต้องอนุมัติเองและเปิดอ่านแล้ว: ซ่อนจุดแดง */
  seen?: boolean;
  onOpen?: () => void;
};

/** เรื่องที่ต้องอนุมัติ: ยังไม่อนุมัติ = สว่าง + จุดแดงมุมการ์ด, อนุมัติแล้ว = สีเทา */
export default function ApprovalCard({ title, meta, detail, approved, canApprove, onApprove, extra, seen, onOpen }: Props) {
  const [open, setOpen] = useState(false);
  const toggle = () => {
    setOpen(!open);
    onOpen?.();
  };
  return (
    <li className={approved ? "card approval done" : "card approval pending"}>
      {!approved && !seen && <span className="dot" role="img" aria-label="รออนุมัติ" />}
      <div className="approval-row">
        <div className="what">
          <button type="button" className="task-toggle title" aria-expanded={open} onClick={toggle}>
            <span aria-hidden="true">{open ? "▾" : "▸"}</span>
            {title}
          </button>
          <div className="note">
            {meta} · {approved ? "อนุมัติแล้ว" : "รออนุมัติ"}
          </div>
        </div>
        {extra}
        {canApprove && (
          <button type="button" className={approved ? "link-btn" : "link-btn solid"} onClick={() => onApprove(!approved)}>
            {approved ? "ยกเลิกอนุมัติ" : "อนุมัติ"}
          </button>
        )}
      </div>
      {open && <div className="approval-detail">{detail || "ไม่มีรายละเอียดเพิ่มเติม"}</div>}
    </li>
  );
}
