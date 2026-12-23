"""วัดผล extract() กับทุก samples/X.txt ที่มี samples/X_expected.json คู่กัน

รัน: cd backend && .venv/bin/python ../eval/run_eval.py   (หรือ python eval/run_eval.py จาก root ด้วย venv ของ backend)
"""

import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.extract import extract, normalize_name  # noqa: E402

SAMPLES = ROOT / "samples"
MIN_RATIO = 0.5


@dataclass
class Score:
    expected: int
    extracted: int
    pairs: list[tuple[dict, dict, float]]
    forbidden_hits: list[str]

    @property
    def recall(self) -> float:
        return len(self.pairs) / self.expected if self.expected else 1.0

    @property
    def precision(self) -> float:
        return len(self.pairs) / self.extracted if self.extracted else 0.0

    @property
    def deadline_ok(self) -> float:
        if not self.pairs:
            return 0.0
        return sum(e["deadline"] == g["deadline"] for e, g, _ in self.pairs) / len(self.pairs)

    @property
    def approver_ok(self) -> float:
        if not self.pairs:
            return 0.0
        hits = sum(
            normalize_name(e["approver"]) == normalize_name(g["approver"]) for e, g, _ in self.pairs
        )
        return hits / len(self.pairs)


def match(expected: list[dict], got: list[dict]) -> list[tuple[dict, dict, float]]:
    """จับคู่หนึ่งต่อหนึ่ง: owner ต้องตรงกัน, ratio ของ task ≥ 0.5, เลือก ratio สูงสุดก่อน"""
    candidates = []
    for i, e in enumerate(expected):
        for j, g in enumerate(got):
            if normalize_name(e["owner"]) != normalize_name(g["owner"]):
                continue
            ratio = SequenceMatcher(None, e["task"], g["task"]).ratio()
            if ratio >= MIN_RATIO:
                candidates.append((ratio, i, j))
    used_e, used_g, pairs = set(), set(), []
    for ratio, i, j in sorted(candidates, reverse=True):
        if i in used_e or j in used_g:
            continue
        used_e.add(i)
        used_g.add(j)
        pairs.append((expected[i], got[j], ratio))
    return pairs


def score(expected: dict, got: list[dict]) -> Score:
    forbidden = [w for w in expected.get("must_not_extract", []) if any(w in g["task"] for g in got)]
    return Score(
        expected=len(expected["action_items"]),
        extracted=len(got),
        pairs=match(expected["action_items"], got),
        forbidden_hits=forbidden,
    )


def attendees_from_transcript(transcript: str) -> list[str]:
    for line in transcript.splitlines():
        if line.startswith("ผู้เข้าประชุม:"):
            names = line.split(":", 1)[1].split(",")
            return [re.sub(r"\(.*?\)", "", n).strip() for n in names if n.strip()]
    return []


def pct(x: float) -> str:
    return f"{x * 100:5.1f}%"


def main() -> int:
    cases = sorted(p for p in SAMPLES.glob("*.txt") if p.with_name(f"{p.stem}_expected.json").exists())
    if not cases:
        print("ไม่พบไฟล์ทดสอบใน samples/")
        return 1

    total_e = total_g = total_pairs = total_dl = total_ap = 0
    forbidden_total = 0
    seconds = []
    for txt in cases:
        expected = json.loads(txt.with_name(f"{txt.stem}_expected.json").read_text("utf-8"))
        transcript = txt.read_text("utf-8")
        attendees = attendees_from_transcript(transcript)
        started = time.perf_counter()
        result = extract(transcript, date.fromisoformat(expected["meeting_date"]), attendees)
        seconds.append(time.perf_counter() - started)
        got = [item.model_dump() for item in result.action_items]
        s = score(expected, got)

        print(f"\n=== {txt.name}  ({seconds[-1]:.1f} วินาที) ===")
        print("summary:\n" + result.summary)
        print("\naction items ที่ดึงได้:")
        paired = {id(g): (e, r) for e, g, r in s.pairs}
        for g in got:
            tag = f"คู่ ratio={paired[id(g)][1]:.2f}" if id(g) in paired else "ไม่มีคู่"
            print(f"  [{tag}] {g['task']} | owner={g['owner']} | deadline={g['deadline']} "
                  f"({g['deadline_text']}) | approver={g['approver']}")
        matched_e = {id(e) for e, _, _ in s.pairs}
        for e in expected["action_items"]:
            if id(e) not in matched_e:
                print(f"  [ตกหล่น] {e['task']} | owner={e['owner']}")
        print(f"recall {pct(s.recall)}  precision {pct(s.precision)}  "
              f"deadline ถูก {pct(s.deadline_ok)}  approver ถูก {pct(s.approver_ok)}  "
              f"must_not_extract ที่หลุด: {s.forbidden_hits or 'ไม่มี'}")

        total_e += s.expected
        total_g += s.extracted
        total_pairs += len(s.pairs)
        total_dl += sum(e["deadline"] == g["deadline"] for e, g, _ in s.pairs)
        total_ap += sum(normalize_name(e["approver"]) == normalize_name(g["approver"]) for e, g, _ in s.pairs)
        forbidden_total += len(s.forbidden_hits)

    recall = total_pairs / total_e if total_e else 1.0
    print("\n=== รวมทุกไฟล์ ===")
    print(f"ไฟล์ทดสอบ        {len(cases)}")
    print(f"recall           {pct(recall)}  ({total_pairs}/{total_e})")
    print(f"precision        {pct(total_pairs / total_g if total_g else 0)}  ({total_pairs}/{total_g})")
    print(f"deadline ถูก      {pct(total_dl / total_pairs if total_pairs else 0)}  ({total_dl}/{total_pairs})")
    print(f"approver ถูก      {pct(total_ap / total_pairs if total_pairs else 0)}  ({total_ap}/{total_pairs})")
    print(f"must_not_extract {forbidden_total} คำหลุด")
    print(f"เวลาเฉลี่ย        {sum(seconds) / len(seconds):.1f} วินาที/การประชุม")
    passed = recall >= 0.8 and forbidden_total == 0
    print("ผล: " + ("ผ่านเป้า (recall ≥ 80% และไม่มีคำต้องห้าม)" if passed else "ยังไม่ถึงเป้า"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
