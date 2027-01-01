#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
인천바람 비서실 — status.json 생성기

워크스페이스의 실제 최신 파일을 읽어 대시보드 데이터(status.json)를 만든다.
  - scheduled-actions/*/action.md   : 일정(스케줄)·제목·일시정지 여부
  - scheduled-actions/*/meta.json   : 마지막 실행·다음 실행 시각
  - scheduled-actions/*/notes.md    : 각 작업의 최신 결과(건수·진행률·마감일)
  - scheduled-actions/*/runs/*      : 오늘 실행 횟수
  - revenue_dashboard/revenue_log.json : 플랫폼별 수익 현황

status.json이 바뀌면 status.json만 커밋·푸시한다(다른 파일은 건드리지 않는다).

⚠️ 이 저장소는 공개(public)다. HTML·JS·status.json에는 메일 주소, 전화번호, 집 주소,
가족 실명, 계정 로그인 ID, 인증 토큰, 게시물 URL을 넣지 않는다. 채널명·건수·시각·요약만 담고,
마지막에 개인정보 패턴을 한 번 더 지운다(clean_text).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SA = ROOT / "scheduled-actions"
REVENUE_LOG = ROOT / "revenue_dashboard" / "revenue_log.json"
STATUS = HERE / "status.json"

BLOG_DAILY_CAP = 21      # 품앗이 일일 상한(action.md)
NEIGHBOR_DAILY_CAP = 6  # 서로이웃 일일 상한(action.md)


# ---------------------------------------------------------------- helpers
def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


def read_json(path: Path) -> dict:
    try:
        return json.loads(read(path))
    except Exception:
        return {}


def private_ids() -> list[str]:
    """로컬 전용(.gitignore) 파일에 적힌 계정 ID. 저장소에는 올라가지 않는다."""
    path = HERE / ".private_ids"
    try:
        return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except Exception:
        return []


IDS = private_ids()


def clean_text(value):
    """공개 저장소에 나가면 안 되는 개인정보 패턴을 지운다."""
    if isinstance(value, str):
        s = value
        s = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "", s)          # 이메일
        s = re.sub(r"https?://\S+", "", s)                      # URL
        s = re.sub(r"\b0\d{1,2}[- )]?\d{3,4}[- ]?\d{4}\b", "", s)  # 전화번호
        s = re.sub(r"\(?0\d{1,2}-\*{2,4}-\d{4}\)?", "", s)            # 가린 전화번호(010-****-0000)
        s = re.sub(r"@[A-Za-z0-9_.]{2,}", "", s)                # @핸들
        s = re.sub(r"[\w-]+\.(?:tistory|blogspot|naver|github)\.(?:com|io)", "블로그", s)
        s = re.sub(r"\b\d{9,}\b", "", s)                        # 게시물 번호·긴 숫자
        for ident in IDS:                                       # 로컬 전용 계정 ID
            s = s.replace(ident, "")
        s = re.sub(r"\s{2,}", " ", s).strip()
        return s
    if isinstance(value, list):
        return [clean_text(v) for v in value]
    if isinstance(value, dict):
        return {k: clean_text(v) for k, v in value.items()}
    return value


def front_matter(text: str) -> str:
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[3:end] if end > 0 else ""


def parse_schedule(front: str) -> list[dict]:
    """action.md 앞머리의 schedule 목록을 (kind, at, weekday, date)로 파싱."""
    out = []
    for block in re.split(r"\n(?=\s*-\s+repeat:)", front):
        if "repeat:" not in block:
            continue
        kind = re.search(r"repeat:\s*(\w+)", block)
        if not kind:
            continue
        at = re.search(r"at:\s*['\"]?(\d{1,2}:\d{2})", block)
        dt = re.search(r"date:\s*'?(\d{4}-\d{2}-\d{2})'?", block)
        wd = re.search(r"weekday:\s*\[([^\]]*)\]", block)
        weekdays = re.findall(r"([a-z]{3})", wd.group(1)) if wd else []
        out.append({
            "kind": kind.group(1),
            "at": at.group(1) if at else None,
            "date": dt.group(1) if dt else None,
            "weekdays": weekdays,
        })
    return out


def load_action(dir_path: Path) -> dict:
    text = read(dir_path / "action.md")
    front = front_matter(text)
    title = re.search(r'^title:\s*"?([^"\n]+)"?', front, re.M)
    meta = read_json(dir_path / "meta.json")
    sched = parse_schedule(front)
    return {
        "dir": dir_path,
        "name": dir_path.name,
        "title": (title.group(1).strip() if title else dir_path.name),
        "paused": bool(re.search(r"^paused:\s*true", front, re.M)),
        "schedule": sched,
        "meta": meta,
    }


def to_kst(iso: str | None):
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST)
    except Exception:
        return None


def occurrences(action: dict, day: date) -> list[str]:
    """해당 날짜의 실행 시각(HH:MM) 목록."""
    out = []
    for s in action["schedule"]:
        if not s["at"]:
            continue
        if s["kind"] == "daily":
            out.append(s["at"])
        elif s["kind"] == "weekly":
            if day.strftime("%a").lower()[:3] in s["weekdays"]:
                out.append(s["at"])
        elif s["kind"] == "once":
            if s["date"] == day.isoformat():
                out.append(s["at"])
    return sorted(set(out))


def runs_today(action: dict, today: date) -> int:
    return len(run_times(action, today))


def run_times(action: dict, today: date) -> list[datetime]:
    """오늘 실행된 회차의 시각(KST) 목록. runs/ 폴더 이름은 UTC 시각이다."""
    runs = action["dir"] / "runs"
    if not runs.is_dir():
        return []
    out = []
    for p in runs.iterdir():
        m = re.match(r"(\d{8})T(\d{6})Z", p.name)
        if not m:
            continue
        try:
            dt = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            local = dt.astimezone(KST)
        except Exception:
            continue
        if local.date() == today:
            out.append(local)
    return sorted(out)


def last_run_kst(action: dict):
    return to_kst(action["meta"].get("last_finished_run_at") or action["meta"].get("last_started_run_at"))


# ---------------------------------------------------------------- sources
def action_dir(*keywords) -> Path:
    """폴더 이름에 키워드가 모두 들어간 scheduled-action 폴더(이름에 지역명을 남기지 않기 위해)."""
    if SA.is_dir():
        for p in SA.iterdir():
            if p.is_dir() and all(k in p.name for k in keywords):
                return p
    return SA / "-".join(keywords)


def find_action(name: str):
    d = SA / name
    return load_action(d) if d.is_dir() else None


def pick(pattern: str, text: str, group: int = 1, flags: int = 0, default=None):
    m = re.search(pattern, text, flags)
    if not m:
        return default
    try:
        return m.group(group)
    except IndexError:
        return default


def num(value, default=None):
    if value is None:
        return default
    try:
        return int(str(value).replace(",", ""))
    except Exception:
        return default


def latest_section(text: str) -> str:
    """notes.md에서 가장 최근 회차(첫 '## ' 블록)만 잘라낸다.
    파일 전체를 훑으면 지난 회차 수치(어제 값)를 집어오기 때문에 반드시 이걸 쓴다."""
    parts = re.split(r"\n(?=##\s)", text or "")
    return parts[1] if len(parts) > 1 else (text or "")


def section_date(section: str):
    m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", section or "")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


INCOME_KIND = {
    "cash": "현금·플랫폼",
    "point": "포인트",
    "voucher": "상품권",
    "usage": "사용 전용 포인트",
    "meal": "식비(식당 체험단)",
}
INCOME_STATUS = {
    "paid": "지급완료",
    "confirmed": "확정",
    "visited": "방문 완료",
    "expected": "예정",
    "review": "검수 대기",
    "unverified": "미확인",
}
STATUS_ORDER = ["paid", "confirmed", "visited", "review", "expected", "unverified"]


def live_balances() -> dict:
    """포인트·잔액은 각 액션의 최신 회차에서 읽어 매시간 갱신한다(실패하면 기록값 유지)."""
    out = {}
    ck = latest_section(read(SA / "🎁-매일-출석체크-및-포인트-적립" / "notes.md"))
    day = section_date(ck)
    # 최신 회차는 잔액을 굵게(`잔액 **26,009원**`) 적는다 — 예전 형식(`잔액 8,971 → 9,009 원`)도 함께 읽는다.
    m = re.search(r"잔액\s*\*\*([\d,]+)\s*원\*\*", ck)
    if m:
        out["npay"] = (num(m.group(1)), day)
    else:
        m = re.search(r"잔액\s*([\d,]+)\s*→\s*([\d,]+)\s*원", ck)
        if m:
            out["npay"] = (num(m.group(2)), day)
    m = re.search(r"모두모여체험단[^\n]{0,80}?([\d,]+)\s*→\s*([\d,]+)\s*P", ck)
    if m:
        out["momoyeo"] = (num(m.group(2)), day)
    m = (re.search(r"보유\s*\*\*([\d,]+)\s*미닛\*\*", ck)
         or re.search(r"미닛\s*\*\*[\d,]+(?:\([^)]*\))?\s*→\s*([\d,]+)\*\*", ck))
    if m:
        out["lifezip"] = (num(m.group(1)), day)
    sv = latest_section(read(SA / "📋-설문조사-14개-패널-매일-점검" / "notes.md"))
    sday = section_date(sv)
    m = (re.search(r"총\s*([\d,]+)\s*P\s*\+\s*티패널\s*([\d,]+)\s*원", sv)
         or re.search(r"총계[:：]?\s*([\d,]+)\s*P\s*\+\s*티패널\s*([\d,]+)\s*원", sv))
    if m:
        out["survey"] = (num(m.group(1)), sday)
        out["survey_voucher"] = (num(m.group(2)), sday)
    return out


def meal_block(log: dict, month_key: str) -> dict:
    """revenue_log.json의 experiences(식당 체험단 원장)에서 **방문을 마친 건만** 식비로 합산한다.
    방문 전·예정·미방문(status != visited)은 수익에 넣지 않는다."""
    exp = log.get("experiences") or {}
    rows = []
    for e in exp.get("items") or []:
        if e.get("status") != "visited":
            continue
        value = num(e.get("benefit"), 0) or 0
        if value <= 0:
            continue
        day = str(e.get("date") or "")
        period = str(e.get("period") or day[:7] or "")
        rows.append({
            "id": e.get("id", ""),
            "date": day,
            "period": period,
            "platform": e.get("platform", ""),
            "name": e.get("name", ""),
            "value": value,
            "detail": clean_text(e.get("detail", "")),
            "label": e.get("name", ""),
            "kind": "meal",
            "status": "visited",
            "note": clean_text(" · ".join(x for x in (
                e.get("platform", ""),
                (f"{day[5:7]}/{day[8:10]} 방문" if len(day) >= 10 else ""),
                e.get("detail", "")) if x)),
        })
    rows.sort(key=lambda r: r["date"], reverse=True)
    return {
        "total": sum(r["value"] for r in rows),
        "month": sum(r["value"] for r in rows if r["period"] == month_key),
        "count": len(rows),
        "month_count": sum(1 for r in rows if r["period"] == month_key),
        "items": rows,
        "policy": exp.get("policy", ""),
        "as_of": exp.get("updated_at", "")[:10] or None,
    }


def income_block(today: date) -> dict:
    """revenue_log.json의 income(항목 원장)을 합산한다.
    피클을 통해 들어온 현금·포인트·상품권·리워드를 모두 수익으로 보고,
    방문을 마친 식당 체험단의 식사권 금액(식비)까지 더한다."""
    log = read_json(REVENUE_LOG) or {}
    inc = log.get("income") or {}
    live = live_balances()

    # 플랫폼 수집 기록(22시 액션)이 이번 달 더 큰 값을 보고했으면 그 값을 쓴다.
    # (월이 바뀌면 month_revenue가 0으로 리셋되므로, 같은 달일 때만 반영한다)
    daily = log.get("daily") or {}
    lk = max(daily) if daily else None
    if lk and lk.startswith(today.strftime("%Y-%m")):
        plat = (daily.get(lk) or {}).get("platforms") or {}
        for pid, key in (("adpost", "naver_adpost"), ("threehours", "three_hours")):
            v = (plat.get(key) or {}).get("month_revenue")
            if isinstance(v, int):
                cur = live.get(pid)
                live[pid] = (max([v] + ([cur[0]] if cur and cur[0] is not None else [])), lk)

    items = []
    for raw in inc.get("items", []):
        it = dict(raw)
        src = live.get(it.get("live") or "")
        if src and src[0] is not None:
            val = src[0]
            if it.get("live") == "npay":
                # 네이버페이 잔액에는 클립 보상 입금분(clip-*)이 이미 들어 있다. 그 입금분은
                # 원장에 별도 항목으로도 있어 이중 합산되지 않게 빼고 반영한다.
                ex = num(pick(r"입금분\s*([\d,]+)\s*원\s*제외", it.get("detail", "")))
                if ex:
                    val = max(0, val - ex)
            it["amount"] = val
            it["as_of"] = src[1] or it.get("as_of")
        items.append(it)

    def amt(it):
        try:
            return int(it.get("amount") or 0)
        except Exception:
            return 0

    counted = [it for it in items if it.get("status") != "unverified"]
    month_key = today.strftime("%Y-%m")
    meals = meal_block(log, month_key)
    groups = []
    for key, label in INCOME_KIND.items():
        val = sum(amt(it) for it in counted if it.get("kind") == key)
        if val:
            groups.append({"key": key, "label": label, "value": val,
                           "count": sum(1 for it in counted if it.get("kind") == key)})
    if meals["total"]:
        groups.append({"key": "meal", "label": INCOME_KIND["meal"],
                       "value": meals["total"], "count": meals["count"]})

    rows = []
    ordered = sorted(
        counted,
        key=lambda x: (STATUS_ORDER.index(x.get("status")) if x.get("status") in STATUS_ORDER else 9,
                       -amt(x)),
    )
    for it in ordered:
        rows.append({
            "id": it.get("id", ""),
            "label": it.get("label", ""),
            "value": amt(it),
            "kind": it.get("kind", "cash"),
            "period": it.get("period", ""),
            "status": INCOME_STATUS.get(it.get("status", ""), ""),
            "note": clean_text(it.get("detail", "")),
        })
    # 식당 체험단 식비는 별도 원장에서 더한다(포인트 리워드와 중복 없음).
    for r in meals["items"]:
        rows.append({
            "id": r.get("id", ""),
            "label": r["label"],
            "value": r["value"],
            "kind": "meal",
            "period": r.get("period", ""),
            "platform": r.get("platform", ""),
            "status": INCOME_STATUS["visited"],
            "note": r["note"],
        })

    base_total = sum(amt(it) for it in counted)
    base_month = sum(amt(it) for it in counted if it.get("period") == month_key)
    return {
        "total": base_total + meals["total"],
        "month_total": base_month + meals["month"],
        "groups": groups,
        "items": rows,
        "count": len(counted) + meals["count"],
        "as_of": max((it.get("as_of") or "") for it in items) if items else None,
        "policy": inc.get("policy", ""),
        "base_total": base_total,
        "base_month": base_month,
        "meal": meals,
    }


def match_platform(it: dict) -> str:
    """수익 원장 항목을 플랫폼 버킷 id로 분류한다."""
    iid = it.get("id", "")
    lbl = it.get("label", "")
    kind = it.get("kind", "")
    if kind == "meal":
        pf = it.get("platform", "")
        return "reviewnote" if "리뷰노트" in pf else "dinnerqueen"
    if iid.startswith("adpost") or "애드포스트" in lbl:
        return "naver_adpost"
    if iid.startswith("threehours") or "세시간전" in lbl:
        return "three_hours"
    if iid.startswith("clip") or "클립" in lbl:
        return "naver_clip"
    if iid.startswith("coupang") or "쿠팡" in lbl:
        return "coupang_partners"
    if iid.startswith("lifezip") or "라이프집" in lbl:
        return "lifezip"
    if iid.startswith("reviewnote") or "리뷰노트" in lbl:
        return "reviewnote"
    if iid.startswith("survey") or iid.startswith("tpanel") or "설문" in lbl or "티패널" in lbl:
        return "survey_panels"
    if iid.startswith("npay") or "네이버페이" in lbl:
        return "npay"
    if iid.startswith("momoyeo") or "모두모여" in lbl:
        return "momoyeo"
    return "etc_voucher"


SURVEY_NOTES = SA / "📋-설문조사-14개-패널-매일-점검" / "notes.md"
THREEHOURS_NOTES = SA / "🎁-세시간전-주간-제휴-및-프로모션" / "notes.md"


def survey_panels() -> list[dict]:
    """설문 점검 notes의 '14개 패널 보유 현황' 표에서 패널별 보유 포인트를 읽는다."""
    sec = latest_section(read(SURVEY_NOTES))
    out = []
    for line in sec.splitlines():
        m = re.match(r"\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", line)
        if not m:
            continue
        name, cur = m.group(2).strip(), m.group(3)
        val = unit = None
        mm = (re.search(r"→\s*\*\*([\d,]+)\s*(P|원|캐시)", cur)
              or re.search(r"\*\*([\d,]+)\s*(P|원|캐시)\*\*", cur))
        if mm:
            val, unit = num(mm.group(1)), mm.group(2)
        else:
            mm = re.search(r"미확인\s*\([^)]*?([\d,]+)\s*(P|원|캐시)", cur)
            if mm:
                val, unit = num(mm.group(1)), mm.group(2)
        if val is None:
            continue
        note = "최근 확인값" if any(k in cur for k in ("미확인", "미접속")) else ""
        out.append({"name": clean_text(name), "value": val, "unit": unit, "note": note})
    return out


def threehours_progress() -> dict:
    """세시간전 notes 최신 회차에서 최소 출금액과 신청·지급 주기를 읽는다."""
    sec = latest_section(read(THREEHOURS_NOTES))
    min_w = 50000
    m = re.search(r"최소\s*(\d[\d,]*)\s*만\s*원", sec)
    if m:
        min_w = (num(m.group(1), 5) or 5) * 10000
    else:
        m = re.search(r"출금 문턱\s*([\d,]+)\s*원", sec)
        if m:
            min_w = num(m.group(1), 50000)
    cycle = pick(r"최소\s*\d[\d,]*\s*만\s*원\s*미달\(([^)]*)\)", sec) or ""
    return {"min_withdraw": min_w, "cycle": clean_text(cycle)}


CASH_EMOJI = {
    "npay": "💚", "survey": "📋", "momoyeo": "🍀", "lifezip": "🏠",
    "naver_clip": "🎥", "naver_adpost": "📰", "three_hours": "🎁",
    "etc_voucher": "🎉", "reviewnote": "📝", "coupang_partners": "🛒",
}


def cashable_block(income: dict) -> dict:
    """실제 현금·포인트·상품권으로 바꿔 쓸 수 있는 몫만 따로 모은다.

    - total = 지금 사용 가능한 잔액(usable) + 확정·지급 대기(pending)
    - 세시간전 '예상'은 확정 전이라 합계와 따로(expected) 표시한다
    - 식비(식당 체험단)·라이프집 미닛·Google 지도 리뷰 포인트는 비현금성(noncash)으로 분리한다
    - total + expected_total + noncash_total 은 전체 누적 수익(income.total)과 같다
    """
    live = live_balances()
    items = income.get("items") or []
    by_id = {it.get("id"): it for it in items if it.get("id")}

    def val(it):
        return int(it.get("value") or 0)

    usable, pending, expected, noncash = [], [], [], []

    # 비현금성: 사용 전용 포인트 + 식비
    for it in items:
        if it.get("kind") == "usage":
            noncash.append({
                "id": it.get("id", ""),
                "emoji": "🏠" if str(it.get("id", "")).startswith("lifezip") else "📍",
                "label": it.get("label", ""), "value": val(it), "note": it.get("note", ""),
            })
    meal = income.get("meal") or {}
    if meal.get("total"):
        noncash.append({
            "id": "meal", "emoji": "🍽️", "label": "식비(식당 체험단)", "value": int(meal["total"]),
            "note": f"방문 완료 {meal.get('count', 0)}건 · 제공 식사권 금액(현금화 아님)",
        })

    # 네이버페이 잔액 — 클립 보상 입금분까지 포함한 실제 잔액. 원장의 npay-balance는 입금분을 뺀 값이라
    # 잔액을 그대로 쓰고, 클립 항목(clip-*)은 입금 완료분을 건너뛴다(이중 합산 방지).
    npay_item = by_id.get("npay-balance") or {}
    clip_dep = num(pick(r"입금분\s*([\d,]+)\s*원\s*제외", npay_item.get("note", ""))) or 0
    npay_live = live.get("npay")
    if npay_live and npay_live[0] is not None:
        npay_val, npay_day = npay_live[0], npay_live[1]
    else:
        npay_val, npay_day = val(npay_item) + clip_dep, None
    if npay_val:
        note = "현금처럼 사용"
        if clip_dep:
            note += f" · 클립 보상 입금분 {clip_dep:,}원 포함"
        if npay_day:
            note += f" · {npay_day[5:7]}/{npay_day[8:10]} 잔액"
        usable.append({"id": "npay", "emoji": CASH_EMOJI["npay"], "label": "네이버페이 포인트",
                       "value": npay_val, "status": "사용 가능", "status_key": "usable", "note": note})

    # 설문 패널 14곳 (보유 포인트 + 티패널 상품권)
    sv, tv = live.get("survey"), live.get("survey_voucher")
    sv_pts = sv[0] if sv else val(by_id.get("survey-points") or {})
    sv_voucher = tv[0] if tv else val(by_id.get("tpanel") or {})
    sv_day = sv[1] if sv else None
    if sv_pts or sv_voucher:
        parts = []
        if sv_pts:
            parts.append(f"보유 포인트 {sv_pts:,}P")
        if sv_voucher:
            parts.append(f"티패널 상품권 {sv_voucher:,}원")
        if sv_day:
            parts.append(f"{sv_day[5:7]}/{sv_day[8:10]} 점검")
        entry = {"id": "survey", "emoji": CASH_EMOJI["survey"], "label": "설문 패널 14곳",
                 "value": sv_pts + sv_voucher, "status": "사용 가능", "status_key": "usable",
                 "note": " · ".join(parts)}
        panels = survey_panels()
        if panels:
            entry["panels"] = panels
        usable.append(entry)

    # 모두모여 포인트(출석 적립)
    mm = live.get("momoyeo")
    if mm and mm[0] is not None:
        mm_val, mm_day = mm[0], mm[1]
    else:
        mm_val = sum(val(it) for it in items if str(it.get("id", "")).startswith("momoyeo"))
        mm_day = None
    if mm_val:
        usable.append({"id": "momoyeo", "emoji": CASH_EMOJI["momoyeo"], "label": "모두모여 포인트",
                       "value": mm_val, "status": "사용 가능", "status_key": "usable",
                       "note": "매일 출석 적립" + (f" · {mm_day[5:7]}/{mm_day[8:10]} 기준" if mm_day else "")})

    # 나머지 원장 항목 — 세시간전/클립/애드포스트/라이프집/리뷰노트/쿠팡/기타
    b = {"three_conf": [], "three_pend": [], "three_exp": [], "clip": [], "adpost": [],
         "coupang": [], "reviewnote": [], "lifezip": [], "other": []}
    for it in items:
        if it.get("kind") in ("usage", "meal"):
            continue
        iid = str(it.get("id", ""))
        if iid in ("npay-balance", "survey-points", "tpanel") or iid.startswith("momoyeo"):
            continue
        note = it.get("note", "")
        if iid.startswith("clip") and re.search(r"(Npay|네이버페이)\s*입금", note):
            continue  # 네이버페이 잔액에 이미 포함
        if iid.startswith("threehours"):
            if it.get("status") == INCOME_STATUS["expected"] or "예상" in it.get("label", ""):
                b["three_exp"].append(it)
            elif "확정' 전환 예정" in note or "확정 전" in note:
                b["three_pend"].append(it)
            else:
                b["three_conf"].append(it)
        elif iid.startswith("clip"):
            b["clip"].append(it)
        elif iid.startswith("adpost"):
            b["adpost"].append(it)
        elif iid.startswith("coupang"):
            b["coupang"].append(it)
        elif iid.startswith("reviewnote"):
            b["reviewnote"].append(it)
        elif iid.startswith("lifezip"):
            b["lifezip"].append(it)
        else:
            b["other"].append(it)

    # 세시간전 출금 진행도
    prog = threehours_progress()
    min_w = prog["min_withdraw"]
    th_conf = sum(val(it) for it in b["three_conf"])
    th_pend = sum(val(it) for it in b["three_pend"])
    th_exp = sum(val(it) for it in b["three_exp"])
    remaining = max(0, min_w - th_conf)
    if th_conf:
        pending.append({"id": "three_hours", "emoji": CASH_EMOJI["three_hours"], "label": "세시간전 확정 수익",
                        "value": th_conf, "status": "출금 가능", "status_key": "pending",
                        "note": (f"출금 가능 {th_conf:,}원" + (f" · 최소 출금 {min_w:,}원까지 {remaining:,}원 남음"
                                                          if remaining else " · 출금 신청 가능"))})
    if th_pend:
        xdate = pick(r"(\d{4}-\d{2}-\d{2})\s*'확정'", " ".join(it.get("note", "") for it in b["three_pend"]))
        pending.append({"id": "three_hours_pending", "emoji": CASH_EMOJI["three_hours"], "label": "세시간전 추첨 보상",
                        "value": th_pend, "status": "지급 대기", "status_key": "pending",
                        "note": "12월 크리스마스 프로모션 추첨 보상" + (f" · {xdate} 확정 전환 예정" if xdate else "")})
    if th_exp:
        expected.append({"id": "three_hours_expected", "emoji": CASH_EMOJI["three_hours"], "label": "세시간전 예상 수익",
                         "value": th_exp, "status": "예상", "status_key": "expected",
                         "note": "확정 전 예상 수익 · 세시간전 예상 수익 현황 기준"})

    for it in b["lifezip"]:
        pending.append({"id": it.get("id", "lifezip-prize"), "emoji": CASH_EMOJI["lifezip"],
                        "label": it.get("label", ""), "value": val(it), "status": "지급 대기",
                        "status_key": "pending", "note": it.get("note", "")})

    if b["clip"]:
        cval = sum(val(it) for it in b["clip"])
        joined = " ".join(it.get("note", "") for it in b["clip"])
        mm = re.search(r"(\d{4})-(\d{2})\s*말\s*일괄\s*지급", joined)
        pay = f"{mm.group(1)}년 {int(mm.group(2))}월 말 지급" if mm else "지급 예정"
        period = max((it.get("period") or "" for it in b["clip"]), default="")
        mon = f"{int(period[5:7])}월 " if len(period) >= 7 and period[5:7].isdigit() else ""
        pending.append({"id": "naver_clip", "emoji": CASH_EMOJI["naver_clip"],
                        "label": f"네이버 클립 {mon}챌린지", "value": cval, "status": "지급 예정",
                        "status_key": "pending", "note": f"{len(b['clip'])}건 완주 확정 · {pay}"})

    if b["adpost"]:
        pending.append({"id": "naver_adpost", "emoji": CASH_EMOJI["naver_adpost"], "label": "네이버 애드포스트",
                        "value": sum(val(it) for it in b["adpost"]), "status": "확정",
                        "status_key": "pending", "note": "지급 가능 잔액 · 정산 대기"})

    if b["reviewnote"]:
        pending.append({"id": "reviewnote", "emoji": CASH_EMOJI["reviewnote"],
                        "label": b["reviewnote"][0].get("label", "리뷰노트"),
                        "value": sum(val(it) for it in b["reviewnote"]), "status": "검수 대기",
                        "status_key": "review", "note": b["reviewnote"][0].get("note", "")})

    if b["coupang"]:
        pending.append({"id": "coupang_partners", "emoji": CASH_EMOJI["coupang_partners"], "label": "쿠팡 파트너스",
                        "value": sum(val(it) for it in b["coupang"]), "status": "확정",
                        "status_key": "pending", "note": b["coupang"][0].get("note", "")})

    for it in b["other"]:
        st = "확정" if it.get("status") in (INCOME_STATUS["confirmed"], INCOME_STATUS["paid"]) else (it.get("status") or "확정")
        pending.append({"id": it.get("id", ""), "emoji": CASH_EMOJI["etc_voucher"], "label": it.get("label", ""),
                        "value": val(it), "status": st, "status_key": "pending", "note": it.get("note", "")})

    usable.sort(key=lambda x: -x["value"])
    pending.sort(key=lambda x: -x["value"])
    usable_total = sum(x["value"] for x in usable)
    pending_total = sum(x["value"] for x in pending)
    expected_total = sum(x["value"] for x in expected)
    noncash_total = sum(x["value"] for x in noncash)
    pct = round(min(100.0, th_conf / min_w * 100.0), 1) if min_w else 0
    return {
        "total": usable_total + pending_total,
        "usable_total": usable_total,
        "pending_total": pending_total,
        "expected_total": expected_total,
        "noncash_total": noncash_total,
        "as_of": income.get("as_of"),
        "items": usable + pending,
        "expected": expected,
        "noncash": noncash,
        "threehours": {
            "confirmed": th_conf, "pending": th_pend, "expected": th_exp,
            "withdrawable": th_conf, "min_withdraw": min_w, "remaining": remaining,
            "progress_pct": pct, "cycle": prog.get("cycle", ""),
        },
        "note": ("현금·포인트·상품권으로 실제 바꿔 쓸 수 있는 항목만 모았어요. 1P=1원으로 환산하고 "
                 "보유·확정·지급 대기까지 합계에 넣었어요. 세시간전 예상 수익은 확정 전이라 합계와 따로 "
                 "표시했고, 식비(식당 체험단)·라이프집 미닛·Google 지도 리뷰 포인트는 현금화되지 않아 제외했어요."),
    }


def collect():
    now = datetime.now(KST)
    today = now.date()

    # ---- 오늘 발행·예약
    blog_dawn = read(SA / "🌙-네이버-블로그-새벽-포스팅" / "notes.md")
    blog_morning = read(SA / "📝-네이버-블로그-아침-포스팅" / "notes.md")
    blog_evening = read(SA / "📝-네이버-블로그-저녁-포스팅" / "notes.md")
    blogspot = read(SA / "📝-블로그-스팟-매일-포스팅" / "notes.md")
    if not blogspot:
        blogspot = read(SA / "📝-블로그스팟-매일-포스팅" / "notes.md")

    blog_slots = set()
    day_tag = today.strftime("%Y-%m-%d")
    for text in (blog_dawn, blog_morning, blog_evening):
        for line in text.splitlines():
            if line.startswith("##") and day_tag in line:
                t = re.search(r"(\d{1,2}:\d{2})", line)
                if t:
                    blog_slots.add(t.group(1))
    blog_done = len(blog_slots)
    next_blog_slot = pick(r"다음 8시간 슬롯은\s*\*\*\d{2}-\d{2}\s*(\d{2}:\d{2})", blog_evening)

    tistory_time = pick(r"오늘 티스토리 발행\s*(\d{2}:\d{2})", blogspot)
    blogspot_time = pick(r"예약:\s*\*\*\d{4}-\d{2}-\d{2}\([^)]*\)\s*(\d{2}:\d{2})", blogspot)

    # ---- 품앗이
    jjim = read(SA / "💬-네이버-블로그-품앗이-댓글-공감" / "notes.md")
    jjim_today = num(pick(rf"\|\s*{day_tag}\s*\|\s*(\d+)\s*\|", jjim), 0)

    # ---- 서로이웃
    neighbor = read(SA / "🤝-네이버-블로그-서로이웃-신청" / "notes.md")
    m = re.search(rf"###\s*{day_tag}.*?누적\s*(\d+)명\s*/\s*(\d+)명", neighbor, re.S)
    neighbor_done = num(m.group(1), 0) if m else 0
    neighbor_cap = num(m.group(2), NEIGHBOR_DAILY_CAP) if m else NEIGHBOR_DAILY_CAP

    # ---- 쿠팡 리뷰
    coupang = read(SA / "🛒-쿠팡-리뷰-순차-등록" / "notes.md")
    cm = re.search(
        r"남은 작성 가능 리뷰\s*(\d+)건\s*/\s*작성한 리뷰\s*(\d+)건\s*/\s*([\d,]+)점\s*/\s*([\d,]+)등",
        coupang,
    )
    c_left, c_written, c_score, c_rank = (num(cm.group(1)), num(cm.group(2)),
                                          num(cm.group(3)), num(cm.group(4))) if cm else (None, None, None, None)
    coupang_today = len(re.findall(rf"\|\s*\d+\s*\|\s*{day_tag}\s*\d{{2}}:\d{{2}}\s*\|", coupang))

    # ---- 클립 (최신 회차만 — 지난 시즌 문구가 남지 않게)
    clip = read(SA / "🎬-네이버-클립-주간-챌린지-기획-및-업로드" / "notes.md")
    clip_sec = latest_section(clip)
    cw = re.search(r"(\d{1,2})월\s*(\d)\s*주차\(([^)]*)\)", clip_sec)
    clip_week_label = f"{cw.group(1)}월 {cw.group(2)}주차" if cw else "이번 주"
    cv = re.search(r"동영상\s*\*{0,2}(\d+)\s*/\s*(\d+)", clip_sec)
    cp = re.search(r"게시물\s*\*{0,2}(\d+)\s*/\s*(\d+)", clip_sec)
    clip_vid = (num(cv.group(1)), num(cv.group(2))) if cv else (0, 3)
    clip_post = (num(cp.group(1)), num(cp.group(2))) if cp else (0, 5)
    clip_week1 = bool(re.search(r"1주차\(12/1[^)]*\)\s*\|\s*\*\*완료\*\*", clip_sec)
                      or "1주차는 **완료**" in clip_sec)
    fm = re.search(r"콘텐츠\s*/\s*팔로워\s*/\s*팔로잉\s*\|\s*\*\*[\d,]+\s*/\s*([\d,]+)", clip_sec)
    clip_followers = num(fm.group(1)) if fm else num(pick(r"팔로워\s*(\d+)\s*명", clip_sec))
    clip_views = (num(pick(r"클립 조회수\s*\*\*([\d,]+)\*\*", clip_sec))
                  or num(pick(r"7일\s*조회수\s*\*\*([\d,]+)\*\*", clip_sec)))

    # ---- 인스타·쓰레드
    insta = read(SA / "🎬-인스타-dotddori-쇼핑-릴스-자동-업로드" / "notes.md")
    insta_today = len(re.findall(rf"\|\s*\d+\s*\|\s*{day_tag}\s*\d{{2}}:\d{{2}}\s*\|", insta))
    insta_last = pick(rf"\|\s*\d+\s*\|\s*{day_tag}\s*(\d{{2}}:\d{{2}})\s*\|", insta)
    insta_next = pick(rf"다음 업로드 가능 시각:\s*{day_tag}\s*(\d{{2}}:\d{{2}})", insta)

    threads = read(SA / "🧵-쓰레드-블로그-추천-댓글-자동화" / "notes.md")
    th_sec = latest_section(threads)
    th = re.search(r"오늘\s*(\d+)\s*/\s*(\d+)\s*건", th_sec)
    th_done, th_cap = (num(th.group(1)), num(th.group(2))) if th else (0, 14)

    # ---- 디너의여왕(체험단)
    dq = read(SA / "👑-디너의여왕-당첨-확인-및-타임트리-등록" / "notes.md")
    d_sd = re.search(r"신청\s*(\d+)\s*/\s*선정\s*(\d+)\s*/\s*리뷰\s*(\d+)", dq)
    dq_apply, dq_selected, dq_reviews = (num(d_sd.group(1)), num(d_sd.group(2)), num(d_sd.group(3))) if d_sd else (None, None, None)
    dq_dates = sorted(
        ((int(mm), int(dd), int(left)) for mm, dd, left in
         re.findall(r"26\.(\d{2})\.(\d{2})\s*\|\s*\*\*(\d+)일\*\*", dq[:6000])),
        key=lambda x: x[2],
    )
    if not dq_dates:
        dq_dates = sorted(
            ((int(mm), int(dd), int(left)) for mm, dd, left in
             re.findall(r"26\.(\d{2})\.(\d{2})\((\d+)일 남음\)", dq[:4000])),
            key=lambda x: x[2],
        )
    dq_next = f"{dq_dates[0][0]:02d}/{dq_dates[0][1]:02d}" if dq_dates else None

    # ---- 체험단 브리핑
    brief_dir = action_dir("체험단", "브리핑", "맛집")
    brief = read(brief_dir / "notes.md")
    brief_sec = latest_section(brief)
    reviewnote_deadline = None
    rn = re.search(r"방문\+리뷰 등록 마감\s*(\d{2})/(\d{2})", brief_sec)
    if rn:
        reviewnote_deadline = f"{rn.group(1)}/{rn.group(2)}"
    announce = pick(r"발표 일정:\s*\*\*(\d{2}/\d{2})\*\*", brief_sec)
    kids_deadline = num(pick(r"오늘\(\d{2}/\d{2}\)\s*마감\s*(\d+)건", brief_sec), 0)
    if not kids_deadline and re.search(r"오늘\s*\d{2}/\d{2}\s*마감", brief_sec):
        kids_deadline = 1
    has_candidates = "오늘 원문 확인 후보" in brief_sec or "오늘 추천 후보" in brief_sec

    # 체험단 플랫폼별 선정·신청(최신 브리핑)
    dq_sel_b = num(pick(r"디너의여왕\*\*:\s*선정\s*(\d+)건", brief_sec))
    dq_app_b = num(pick(r"디너의여왕\*\*:[^\n]*?신청\s*(\d+)건", brief_sec))
    gn_sel = num(pick(r"강남맛집\*\*:\s*선정\s*(\d+)", brief_sec), 0)
    rn_sel = num(pick(r"리뷰노트\*\*:\s*선정\s*(\d+)", brief_sec), 0)
    cloud_app = num(pick(r"클라우드리뷰\*\*:\s*신청\s*(\d+)", brief_sec), 0)
    me = re.search(r"([^\s·—]+?)\((\d{1,2}/\d{1,2})\s*D-\d+\)", brief_sec)
    exp_next_name, exp_next_date = (me.group(1), me.group(2)) if me else (None, None)
    dq_sel_n = dq_sel_b if dq_sel_b is not None else (dq_selected or 0)
    dq_app_n = dq_app_b if dq_app_b is not None else (dq_apply or 0)
    exp_selected = dq_sel_n + gn_sel + rn_sel
    exp_next_date = exp_next_date or dq_next

    # ---- 출석체크 (최신 회차)
    checkin = read(SA / "🎁-매일-출석체크-및-포인트-적립" / "notes.md")
    ck_sec = latest_section(checkin)
    np_point = (num(pick(r"오늘\s*\*\*\+?([\d,]+)원\*\*", ck_sec))
                or num(pick(r"오늘\s*\+([\d,]+)원", ck_sec)))
    np_balance = (num(pick(r"잔액\s*([\d,]+)\s*→\s*([\d,]+)\s*원", ck_sec, 2))
                  or num(pick(r"잔액\s*\*\*([\d,]+)원\*\*", ck_sec)))
    mm_point = num(pick(r"모두모여체험단[^\n]{0,40}?\+(\d+)P", ck_sec))
    lp_minutes = (num(pick(r"보유\s*\*\*([\d,]+)\s*미닛\*\*", ck_sec))
                  or num(pick(r"미닛\s*\*\*[\d,]+(?:\([^)]*\))?\s*→\s*([\d,]+)\*\*", ck_sec)))

    # ---- 수익 (플랫폼 수집 기록 + 피클 통해 들어온 수익 원장)
    revenue = read_json(REVENUE_LOG)
    daily = revenue.get("daily", {})
    latest_key = max(daily.keys()) if daily else None
    latest = daily.get(latest_key, {}) if latest_key else {}
    rsum = latest.get("summary", {})
    today_revenue = rsum.get("today_revenue")
    income = income_block(today)
    month_revenue = income["month_total"]
    cashable = cashable_block(income)

    # ---- 액션 전부
    actions = {}
    if SA.is_dir():
        for p in sorted(SA.iterdir()):
            if p.is_dir() and (p / "action.md").exists():
                a = load_action(p)
                actions[a["name"]] = a

    runs_today_total = sum(runs_today(a, today) for a in actions.values())

    # ---- 타임라인
    TRACK = [
        ("🌙-네이버-블로그-새벽-포스팅", "블로그 새벽 슬롯", "📝", "blog"),
        ("📝-네이버-블로그-아침-포스팅", "블로그 아침 슬롯", "📝", "blog"),
        ("🌐-티스토리-주간-포스팅", "티스토리 포스팅", "🌐", "tistory"),
        ("📝-블로그스팟-매일-포스팅", "블로그스팟 포스팅", "📝", "blogspot"),
        ("📝-네이버-블로그-저녁-포스팅", "블로그 저녁 슬롯", "📝", "blog"),
        ("🎬-인스타-dotddori-쇼핑-릴스-자동-업로드", "인스타 릴스", "🎬", "insta"),
        ("🧵-쓰레드-블로그-추천-댓글-자동화", "쓰레드 추천 댓글", "🧵", "threads"),
        ("🎬-네이버-클립-주간-챌린지-기획-및-업로드", "네이버 클립", "🎬", "clip"),
        ("🛒-쿠팡-리뷰-순차-등록", "쿠팡 리뷰", "🛒", "coupang"),
        ("🤝-네이버-블로그-서로이웃-신청", "서로이웃 신청", "🤝", "neighbor"),
        ("🎁-매일-출석체크-및-포인트-적립", "출석·포인트 적립", "🎁", "checkin"),
        (brief_dir.name, "체험단 브리핑", "🍽️", "brief"),
        ("👑-디너의여왕-당첨-확인-및-타임트리-등록", "체험단 발표 점검", "👑", "dinner"),
        ("🎁-세시간전-주간-제휴-및-프로모션", "세시간전 제휴 점검", "🎁", "three"),
        ("💰-수익화-파이프라인-매일-점검-및-발굴", "수익화 파이프라인 점검", "💰", "money"),
        ("📊-매일-수익-현황-대시보드-보고", "수익 현황 집계", "📊", "revenue"),
        ("📌-미완료-할일-및-미션-리마인드", "미완료 항목 리마인드", "📌", "todo"),
    ]

    notes = {
        "blog": f"오늘 {blog_done}슬롯 발행·예약" + (f" · 다음 {next_blog_slot}" if next_blog_slot else ""),
        "tistory": (f"{tistory_time} 발행" if tistory_time else "오늘 발행 기록 확인 중"),
        "blogspot": (f"{blogspot_time} 예약 발행" if blogspot_time else "오늘 예약 확인 중"),
        "insta": (f"오늘 {insta_today}편 업로드" + (f" · 다음 {insta_next} 이후" if insta_next else "")),
        "threads": f"오늘 {th_done}/{th_cap}건 등록",
        "clip": f"{clip_week_label} 동영상 {clip_vid[0]}/{clip_vid[1]} · 게시물 {clip_post[0]}/{clip_post[1]}",
        "coupang": (f"오늘 {coupang_today}건 등록" + (f" · 남은 {c_left}건" if c_left is not None else "")),
        "neighbor": f"누적 {neighbor_done}/{neighbor_cap}명",
        "checkin": ("네이버페이·모두모여·라이프집 적립 완료"
                    + (f" · 라이프집 {lp_minutes:,}미닛" if lp_minutes is not None else "")),
        "brief": ("13시 브리핑 · 후보 확인" if has_candidates else "13시 브리핑 완료"),
        "dinner": "신규 당첨 0건" + (f" · 리뷰 마감 {dq_next}" if dq_next else ""),
        "three": "주간 제휴·프로모션 점검",
        "money": "수익화 수단 점검·발굴",
        "revenue": "플랫폼 수익 수집",
        "todo": "오늘 미완료 항목 정리",
    }

    # 슬롯별 메모
    slot_notes = {
        "blog": {"02:00": "02:10 예약 발행", "10:00": "10:10 예약 발행", "18:00": "18:10 이후 예약 필요"},
        "tistory": {},
        "blogspot": {},
        "insta": {"03:30": "화면 확인 · 8시간 간격 조정", "11:30": "8시간 미달로 건너뜀", "19:30": "릴스 1편 예정"},
        "threads": {},  # 최신 회차 수치를 그대로 쓴다(고정 문구가 어제 값을 남기지 않게)
        "clip": {},
        "neighbor": {},
        "checkin": {},
        "brief": {},
        "dinner": {},
        "three": {},
        "money": {},
        "revenue": {},
        "todo": {},
    }

    timeline = []
    for dirname, label, emoji, key in TRACK:
        a = actions.get(dirname)
        if not a:
            continue
        if a["paused"] and key != "coupang":
            continue
        slots = occurrences(a, today)
        if key == "coupang":
            # 쿠팡은 회차가 계속 밀리는 once 예약이다. 일시정지면 예약이 잡히지 않는다.
            nxt = to_kst(a["meta"].get("next_run_at"))
            slots = [nxt.strftime("%H:%M")] if nxt and nxt.date() == today else slots
        runs = run_times(a, today)
        for slot in slots:
            hh, mm = map(int, slot.split(":"))
            slot_dt = datetime.combine(today, datetime.min.time()).replace(hour=hh, minute=mm, tzinfo=KST)
            done = any(slot_dt - timedelta(minutes=10) <= r < slot_dt + timedelta(minutes=55) for r in runs)
            state = "done" if done else ("past" if slot_dt + timedelta(minutes=45) < now else "upcoming")
            note = (slot_notes.get(key) or {}).get(slot) or notes.get(key, "")
            if a["paused"]:
                state, note = "paused", "일시정지 상태 · 실행 예약 없음"
            elif key == "blog" and any(
                abs(int(s.split(":")[0]) * 60 + int(s.split(":")[1])
                    - (hh * 60 + mm)) <= 30
                for s in blog_slots
            ):
                state, note = "done", note
            elif key == "insta" and slot == "03:30" and insta_last and insta_last <= "12:00":
                state, note = "done", f"{insta_last} 업로드 (간격 조정)"
            elif key == "insta" and slot == "11:30" and "8시간 미달" in insta:
                state, note = "skipped", "8시간 간격 미달로 건너뜀 · 19:30에 업로드"
            timeline.append({
                "time": slot,
                "title": label,
                "emoji": emoji,
                "note": clean_text(note),
                "state": state,
                "group": "오늘",
            })

    order = {"done": 0, "skipped": 1, "past": 2, "paused": 3, "upcoming": 4}
    timeline.sort(key=lambda x: (x["time"], order[x["state"]]))

    # 다가오는 일정(마감·발표)
    upcoming = []
    if announce:
        upcoming.append({"date": announce, "title": "체험단 신청 발표", "note": "디너의여왕 발표일", "emoji": "🎁"})
    if dq_next:
        upcoming.append({"date": dq_next, "title": "체험단 체험·리뷰 마감",
                         "note": f"{exp_next_name or '디너의여왕'} · 마감일 엄수", "emoji": "👑"})
    if reviewnote_deadline:
        upcoming.append({"date": reviewnote_deadline, "title": "리뷰노트 방문·리뷰 마감", "note": "첫 당첨 캠페인", "emoji": "🍽️"})
    for name, label in (("🎨-디자인허브-심사-결과-확인", "디자인허브 심사 결과"),
                        ("🎨-디자인허브-프리미엄-20종-제출", "디자인허브 제출 마감")):
        a = actions.get(name)
        if a and not a["paused"]:
            for s in a["schedule"]:
                if s["kind"] == "once" and s["date"] and s["date"] >= today.isoformat():
                    d = datetime.strptime(s["date"], "%Y-%m-%d").date()
                    upcoming.append({"date": d.strftime("%m/%d"), "title": label,
                                     "note": f"{s['at'] or ''} 예정", "emoji": "🎨"})
    # 같은 날짜·제목 중복 제거
    seen, uniq = set(), []
    for u in upcoming:
        k = (u["date"], u["title"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(u)
    upcoming = uniq[:6]

    # 확인 대기
    pending = []
    if kids_deadline:
        pending.append({
            "title": f"오늘 마감 키즈 체험단 {kids_deadline}건",
            "note": "인스타 설문·공개 댓글 참여는 직접 하셔야 해요",
            "urgency": "high",
        })
    if has_candidates:
        pending.append({
            "title": "체험단 신규 후보 — 신청할까요?",
            "note": "13시 브리핑 후보 중 집에서 가까운 곳만 골랐어요",
            "urgency": "normal",
        })
    if any(it["label"] == "라이프집 집업 참가상" and it["value"] > 0 for it in income["items"]):
        pending.append({
            "title": "라이프집 참가상 20만 원 지급 확인",
            "note": "확정폼·구매 예정 리스트 제출 완료 · 문자 안내 후 네이버페이로 지급",
            "urgency": "high",
        })

    # 루틴
    routines = []
    routines.append({"name": "품앗이 댓글·공감", "done": jjim_today, "total": BLOG_DAILY_CAP,
                     "note": "일일 상한" if jjim_today >= BLOG_DAILY_CAP else "진행 중"})
    routines.append({"name": "서로이웃 신청", "done": neighbor_done, "total": neighbor_cap, "note": "5회 × 2명"})
    routines.append({"name": "블로그 8시간 3슬롯", "done": blog_done, "total": 3, "note": "02 · 10 · 18시"})
    checkin_done = sum(1 for v in (np_point, mm_point, lp_minutes) if v is not None)
    routines.append({
        "name": "출석·포인트 적립", "done": checkin_done, "total": 3,
        "note": clean_text("네이버페이 %s원 · 모두모여 %sP · 라이프집 %s미닛" % (
            f"+{np_point}" if np_point is not None else "-",
            f"+{mm_point}" if mm_point is not None else "-",
            f"{lp_minutes:,}" if lp_minutes is not None else "-")),
    })
    coupang_next = next((t["time"] for t in timeline if t["title"] == "쿠팡 리뷰" and t["state"] == "upcoming"), None) or "17:04"
    if c_written is not None and c_left is not None:
        routines.append({"name": "쿠팡 리뷰 누적", "done": c_written, "total": c_written + c_left,
                         "note": f"오늘 {coupang_today}건 · 남은 {c_left}건 · {coupang_next} 다음 회차"})
    routines.append({"name": "쓰레드 추천 댓글", "done": th_done, "total": th_cap, "note": f"1시간 1건 · 하루 {th_cap}건"})
    routines.append({"name": f"{clip_week_label} 클립 동영상", "done": clip_vid[0], "total": clip_vid[1] or 3,
                     "note": f"게시물 {clip_post[0]}/{clip_post[1]} · 1주차 4,000원 확정"})

    # 수익 플랫폼 (누적치 기준 + 클릭 시 상세현황)
    month_key = today.strftime("%Y-%m")
    plat_latest = latest.get("platforms", {}) if latest else {}

    def _entry_for(it):
        return {
            "label": it["label"],
            "value": it["value"],
            "status": it.get("status", ""),
            "note": it.get("note", ""),
        }

    plat_buckets = {}
    for it in income["items"]:
        pid = match_platform(it)
        plat_buckets.setdefault(pid, []).append(it)

    PLATFORM_META = [
        ("dinnerqueen", "디너의여왕", "👑", "체험단(식비)"),
        ("lifezip", "라이프집", "🏠", "포인트·경품"),
        ("reviewnote", "리뷰노트", "📝", "체험단·포인트"),
        ("three_hours", "세시간전", "🎁", "제휴·여행"),
        ("naver_clip", "네이버 클립", "🎥", "숏폼·챌린지"),
        ("naver_adpost", "네이버 애드포스트", "📰", "블로그 광고"),
        ("survey_panels", "설문 패널 14곳", "📋", "설문·상품권"),
        ("etc_voucher", "이벤트·경품", "🎉", "무료응모·당첨"),
        ("npay", "네이버페이 적립", "💚", "출석·클릭 적립"),
        ("momoyeo", "모두모여체험단", "🍀", "출석 포인트"),
        ("coupang_partners", "쿠팡 파트너스", "🛒", "제휴·쇼핑"),
        ("naver_shopconnect", "네이버 쇼핑커넥트", "🛍️", "제휴·쇼핑"),
        ("naver_travelconnect", "네이버 여행커넥트", "✈️", "제휴·여행"),
        ("gmarket_curator", "G마켓 큐레이터", "🟨", "제휴·쇼핑"),
        ("tenping", "텐핑", "📱", "제휴·광고"),
        ("linkprice", "링크프라이스", "🔗", "제휴·광고"),
    ]

    platforms = []
    for pid, label, emoji, cat in PLATFORM_META:
        entries_raw = plat_buckets.get(pid, [])
        p_raw = plat_latest.get(pid) or {}
        cum_val = sum(e["value"] for e in entries_raw)
        if not entries_raw and isinstance(p_raw.get("month_revenue"), int):
            cum_val = p_raw["month_revenue"]
        month_val = sum(e["value"] for e in entries_raw if e.get("period") == month_key)
        if not entries_raw and isinstance(p_raw.get("month_revenue"), int):
            month_val = p_raw["month_revenue"]
        today_val = p_raw.get("today_revenue") if isinstance(p_raw.get("today_revenue"), int) else 0

        clicks = p_raw.get("clicks")
        stats = [
            ["누적 수익", f"{cum_val:,}원"],
            ["이번 달", f"{month_val:,}원"],
        ]
        if pid == "naver_clip" and clip_followers is not None:
            stats.append(["팔로워 / 7일 조회", f"{clip_followers}명 / {clip_views or '-'}회"])
        elif clicks is not None:
            stats.append(["최근 클릭", f"{clicks}회"])
        elif entries_raw:
            stats.append(["집계 건수", f"{len(entries_raw)}건"])
        else:
            stats.append(["오늘 수익", f"{today_val:,}원"])

        if cum_val > 0:
            p_status = "수익 발생"
        elif clicks:
            p_status = "클릭 유입"
        else:
            p_status = "진행 중"

        note_parts = []
        if p_raw.get("sub"):
            note_parts.append(p_raw["sub"])
        elif entries_raw:
            note_parts.append(f"{len(entries_raw)}건 누적")
        else:
            note_parts.append("수익 집계 대기")

        if entries_raw:
            detail_note = clean_text(p_raw.get("note") or f"총 {len(entries_raw)}건의 누적 내역이 집계되어 있어요.")
        else:
            detail_note = clean_text(p_raw.get("note") or p_raw.get("sub") or "아직 확정된 수익이 없어요.")

        platforms.append({
            "id": pid,
            "label": label,
            "emoji": emoji,
            "category": cat,
            "status": p_status,
            "value": cum_val,
            "month_value": month_val,
            "today_value": today_val,
            "note": clean_text(" · ".join(note_parts)),
            "detail_note": detail_note,
            "stats": stats,
            "entries": [_entry_for(e) for e in entries_raw],
        })

    platforms.sort(key=lambda x: (-x["value"], x["label"]))
    platform_pending = []
    short_states = {
        "google_adsense": "사이트 '주의 필요' · 수입 0원",
        "impact": "대시보드 미표시 · 수치 미확인",
    }
    skip_pending = {"clip_challenge_reward", "clip_challenge_december", "three_hours_rewards_paid"}
    for key, p in (latest.get("pending") or {}).items():
        if key in skip_pending or not isinstance(p, dict) or not p.get("label"):
            continue
        state = short_states.get(key) or clean_text(str(p.get("state", "")))[:40]
        platform_pending.append({"label": p["label"], "state": state})
    platform_pending.append({"label": "미리캔버스 로열티", "state": "누적 10만 원 미만 · 정산 전"})
    platform_pending.append({"label": "르니브 세럼 사례비", "state": "선정 미통지 · 30만 원 제안"})
    # 채널 카드
    insta_next_slot = next((t["time"] for t in timeline if t["title"] == "인스타 릴스" and t["state"] == "upcoming"), None) or insta_next
    channels = [
        {
            "id": "naver-blog",
            "name": "네이버 블로그",
            "emoji": "📝",
            "badge": "직접 발행",
            "tone": "mint" if jjim_today >= BLOG_DAILY_CAP else "sky",
            "lines": ["발행은 직접 · 8시간 간격 유지", f"권장 슬롯 {next_blog_slot or '18:10'}",
                      f"품앗이 {jjim_today}/{BLOG_DAILY_CAP}"],
            "detail": {
                "summary": "글 원고·사진·복붙용 HTML을 받아 직접 예약발행하는 방식이에요. 02·10·18시 슬롯을 8시간 간격으로 채웁니다.",
                "stats": [["발행 방식", "직접"], ["권장 슬롯", next_blog_slot or "18:10"],
                          ["품앗이", f"{jjim_today}/{BLOG_DAILY_CAP}"], ["서로이웃", f"{neighbor_done}/{neighbor_cap}"]],
                "items": ["원고·사진 전달 후 직접 예약발행", f"{next_blog_slot or '18:10'} 다음 슬롯",
                          f"품앗이 {jjim_today}/{BLOG_DAILY_CAP}건 · 서로이웃 {neighbor_done}/{neighbor_cap}명"],
            },
        },
        {
            "id": "tistory",
            "name": "티스토리·블로그스팟",
            "emoji": "🌐",
            "badge": "정상" if tistory_time else "확인",
            "tone": "sky",
            "lines": [f"티스토리 {tistory_time or '—'} 발행",
                      f"블로그스팟 {blogspot_time or '19:00'} 예약", "애드센스 검토 중"],
            "detail": {
                "summary": "애드센스 승인을 목표로 두 블로그에 매일 1건씩, 8시간 이상 간격으로 올리고 있어요.",
                "stats": [["티스토리", tistory_time or "—"], ["블로그스팟", blogspot_time or "19:00"],
                          ["간격", "8시간+"], ["애드센스", "검토 중"]],
                "items": ["티스토리 오늘 글 발행 완료", "블로그스팟 19:00 예약 발행",
                          "애드포스트 재검수 12/01 09:00"],
            },
        },
        {
            "id": "sns",
            "name": "인스타·쓰레드",
            "emoji": "🎬",
            "badge": f"오늘 {insta_today}편",
            "tone": "peach",
            "lines": [f"인스타 릴스 오늘 {insta_today}편", f"다음 업로드 {insta_next_slot}",
                      f"쓰레드 댓글 {th_done}/{th_cap}"],
            "detail": {
                "summary": f"릴스는 8시간 간격으로, 쓰레드는 1시간에 1건씩 올리고 있어요. 오늘 쓰레드는 {th_done}/{th_cap}건이에요.",
                "stats": [["릴스", f"오늘 {insta_today}편"], ["다음 업로드", insta_next_slot],
                          ["쓰레드", f"{th_done}/{th_cap}"], ["프로필 링크", "연결됨"]],
                "items": [f"오늘 릴스 {insta_today}편 업로드", f"쓰레드 추천 댓글 {th_done}/{th_cap}건",
                          f"{insta_next_slot} 다음 릴스 예정"],
            },
        },
        {
            "id": "clip",
            "name": "네이버 클립",
            "emoji": "🎥",
            "badge": f"{clip_week_label} 진행" if clip_vid[0] is not None else "확인 중",
            "tone": "lilac",
            "lines": [f"{clip_week_label} 동영상 {clip_vid[0]}/{clip_vid[1]} · 게시물 {clip_post[0]}/{clip_post[1]}",
                      "12월 1주차 완주 · 4,000원 확정" if clip_week1 else "12월 1주차 확인 중",
                      f"팔로워 {clip_followers if clip_followers is not None else '-'} · 7일 조회 {clip_views or '-'}"],
            "detail": {
                "summary": "12월 챌린지는 주마다 동영상·게시물 미션을 채우면 리워드가 확정돼요. 남은 업로드 슬롯(8시간 간격)으로는 두 미션을 함께 끝낼 수 없어 이번 주 상한은 4,000원이에요.",
                "stats": [[clip_week_label, f"동영상 {clip_vid[0]}/{clip_vid[1]}"],
                          ["게시물", f"{clip_post[0]}/{clip_post[1]}"],
                          ["11월 확정", "14,000원"],
                          ["팔로워", f"{clip_followers if clip_followers is not None else '-'}/1,000"]],
                "items": ["1주차(12/1~7) 완주 · 4,000원 확정(2027-01 말 지급)",
                          f"{clip_week_label} 동영상 {clip_vid[0]}/{clip_vid[1]} · 게시물 {clip_post[0]}/{clip_post[1]}",
                          "광고 수익 0원 · 팔로워 1,000명 조건 미달"],
            },
        },
        {
            "id": "coupang",
            "name": "쿠팡 리뷰·출석",
            "emoji": "🛒",
            "badge": f"대기 {c_left}건" if c_left is not None else "진행",
            "tone": "cream",
            "lines": [f"오늘 리뷰 {coupang_today}건 등록",
                      f"남은 작성 가능 {c_left}건" if c_left is not None else "남은 건수 확인 중",
                      f"{c_score:,}점 · {c_rank:,}등" if c_score and c_rank else "점수 집계 중"],
            "detail": {
                "summary": "1~2시간 간격으로 리뷰 1건씩. 다음 회차는 " + coupang_next + "에 예약돼 있어요.",
                "stats": [["오늘 등록", f"{coupang_today}건"], ["남은 건수", f"{c_left}건" if c_left else "—"],
                          ["리뷰 점수", f"{c_score:,}" if c_score else "—"],
                          ["랭킹", f"{c_rank:,}등" if c_rank else "—"]],
                "items": ["14:08 리뷰 15회차 등록", "15:40 리뷰 16회차 등록", f"{coupang_next} 다음 회차 예약"],
            },
        },
        {
            "id": "experience",
            "name": "체험단·공모전",
            "emoji": "🍽️",
            "badge": f"선정 {exp_selected}건" if exp_selected else "진행",
            "tone": "rose",
            "lines": [f"디너의여왕 선정 {dq_sel_n} · 신청 {dq_app_n}건",
                      f"강남맛집 {gn_sel} · 리뷰노트 {rn_sel} · 클라우드리뷰 신청 {cloud_app}",
                      f"가장 급한 체험 {exp_next_date} · {exp_next_name}" if exp_next_date else "다음 체험 일정 확인 중"],
            "detail": {
                "summary": "13시 브리핑에서 발표·마감을 확인하고, 리뷰 마감이 가까운 체험부터 예약·방문을 챙기고 있어요.",
                "stats": [["디너의여왕", f"선정 {dq_sel_n} / 신청 {dq_app_n}"],
                          ["강남·리뷰노트", f"선정 {gn_sel + rn_sel}"],
                          ["다음 마감", exp_next_date or dq_next or "—"],
                          ["리뷰노트 5,000P", "검수 대기"]],
                "items": [f"디너의여왕 선정 {dq_sel_n}건 — 체험 예약 필요",
                          "리브봄 유아안전가위 선정(배송형)" if rn_sel else "리뷰노트 선정 확인 중",
                          "리뷰노트 마돈돈 5,000P 검수 대기"],
            },
        },
    ]

    # KPI
    upcoming_today = sum(1 for t in timeline if t["state"] == "upcoming")
    kpis = [
        {"label": "가동 채널", "value": "8", "unit": "채널", "sub": "자동 운영 중"},
        {"label": "오늘 완료", "value": str(runs_today_total), "unit": "회", "sub": f"발행·예약 {blog_done + insta_today}건"},
        {"label": "예약·대기", "value": str(upcoming_today + len(pending)), "unit": "건",
         "sub": f"예약 {upcoming_today} · 확인 {len(pending)}"},
        {"label": "누적 수익", "value": f"{income['total']:,}" if isinstance(income.get("total"), int) else "—",
         "unit": "원",
         "sub": (f"이번 달 {month_revenue:,}원 · 식비 {income['meal']['total']:,}원 포함"
                 if income["meal"]["count"] and isinstance(month_revenue, int)
                 else f"이번 달 {month_revenue:,}원 · 포인트 포함" if isinstance(month_revenue, int) else "누적 합계")},
    ]

    # 인사말
    next_slot = next((t for t in timeline if t["state"] == "upcoming"), None)
    if jjim_today >= BLOG_DAILY_CAP and next_slot:
        greeting = f"오늘 품앗이 {jjim_today}건 다 채웠고, {next_slot['time'][:2]}시 {next_slot['title']} 대기 중이에요!"
    elif next_slot:
        greeting = f"지금까지 {runs_today_total}회 돌렸고, 다음은 {next_slot['time']} {next_slot['title']}이에요!"
    else:
        greeting = "오늘 예정된 작업을 모두 마쳤어요. 편히 쉬세요!"

    weekday = "월화수목금토일"[now.weekday()]
    zero_platforms = " · ".join(p["label"] for p in platforms
                                if not p.get("value") and p["label"] != "쿠팡 파트너스")
    rev_note = ("피클을 통해 들어온 현금·포인트·상품권·리워드를 모두 합산했어요. "
                "포인트는 1P=1원으로 환산하고, 현금화할 수 없는 사용 전용 포인트는 따로 표시해요. "
                f"방문을 마친 식당 체험단의 식사권 금액({income['meal']['count']}건)도 식비로 함께 더했어요.")
    if zero_platforms:
        rev_note += f" 제휴·광고 실적이 아직 0원인 곳: {zero_platforms}."

    status = {
        "generated_at": now.isoformat(timespec="seconds"),
        "date_label": f"{now.month}월 {now.day}일 ({weekday})",
        "live": now.strftime("%m.%d %H:%M"),
        "greeting": greeting,
        "kpis": kpis,
        "channels": channels,
        "timeline": timeline,
        "upcoming": upcoming,
        "routines": routines,
        "revenue": {
            "currency": "KRW",
            "total": income["total"],
            "month_total": month_revenue if isinstance(month_revenue, int) else None,
            "meal": {
                "total": income["meal"]["total"],
                "month": income["meal"]["month"],
                "count": income["meal"]["count"],
                "month_count": income["meal"]["month_count"],
                "items": income["meal"]["items"],
                "as_of": income["meal"]["as_of"],
                "policy": clean_text(income["meal"]["policy"]),
            },
            "today_total": today_revenue if isinstance(today_revenue, int) else None,
            "as_of": income["as_of"] or latest_key,
            "count": income["count"],
            "groups": income["groups"],
            "items": income["items"],
            "platforms": platforms,
            "cashable": cashable,
            "pending": platform_pending[:4],
            "note": clean_text(rev_note),
        },
        "pending": pending,
        "footer": {
            "source": "scheduled-actions · revenue_log",
            "note": "개인정보 없이 운영 수치만 담은 공개 대시보드",
        },
    }
    return clean_text(status)


# ---------------------------------------------------------------- git
def git(*args, check=False):
    return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, check=check)


def commit_and_push(stamp: str):
    git("add", "status.json")
    diff = git("diff", "--cached", "--quiet")
    if diff.returncode == 0:
        print("status.json 변경 없음 — 커밋 생략")
        return False
    git("commit", "-m", f"chore: update status {stamp}", check=True)
    push = git("push", "origin", "main")
    if push.returncode != 0:
        print("push 실패:", push.stderr.strip()[:400])
        return False
    print("status.json 커밋·푸시 완료")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true", help="status.json만 쓰고 커밋·푸시하지 않음")
    ap.add_argument("--force", action="store_true", help="데이터가 같아도 다시 쓰고 커밋")
    args = ap.parse_args()

    status = collect()

    # 생성 시각만 달라진 경우는 파일을 그대로 둔다(불필요한 커밋·푸시 방지)
    if STATUS.exists() and not args.force:
        try:
            prev = json.loads(STATUS.read_text(encoding="utf-8"))
            volatile = ("generated_at", "live")
            a = {k: v for k, v in status.items() if k not in volatile}
            b = {k: v for k, v in prev.items() if k not in volatile}
            if a == b:
                print(f"status.json 변경 없음 — 생성 생략 ({status['live']})")
                return 0
        except Exception:
            pass

    STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"status.json 생성: {STATUS}  ({status['generated_at']})")
    print(f"  채널 {len(status['channels'])} · 타임라인 {len(status['timeline'])} · 대기 {len(status['pending'])}")
    if not args.no_push:
        commit_and_push(datetime.now(KST).strftime("%Y-%m-%d %H:%M"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
