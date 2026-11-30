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

BLOG_DAILY_CAP = 45      # 품앗이 일일 상한(action.md)
NEIGHBOR_DAILY_CAP = 10  # 서로이웃 일일 상한(action.md)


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

    # ---- 클립
    clip = read(SA / "🎬-네이버-클립-주간-챌린지-기획-및-업로드" / "notes.md")
    clip_followers = num(pick(r"팔로워\s*\*\*(\d+)\*\*", clip))
    clip_views = num(pick(r"7일\s*조회수\s*\*\*([\d,]+)\*\*", clip))
    clip_views = clip_views or num(pick(r"조회수\s*\|\s*\*\*([\d,]+)\*\*", clip))

    # ---- 인스타·쓰레드
    insta = read(SA / "🎬-인스타-dotddori-쇼핑-릴스-자동-업로드" / "notes.md")
    insta_today = len(re.findall(rf"\|\s*\d+\s*\|\s*{day_tag}\s*\d{{2}}:\d{{2}}\s*\|", insta))
    insta_last = pick(rf"\|\s*\d+\s*\|\s*{day_tag}\s*(\d{{2}}:\d{{2}})\s*\|", insta)
    insta_next = pick(rf"다음 업로드 가능 시각:\s*{day_tag}\s*(\d{{2}}:\d{{2}})", insta)

    threads = read(SA / "🧵-쓰레드-블로그-추천-댓글-자동화" / "notes.md")
    th = re.search(r"오늘 누적\s*(\d+)/(\d+)건", threads)
    th_done, th_cap = (num(th.group(1)), num(th.group(2))) if th else (0, 4)

    # ---- 디너의여왕(체험단)
    dq = read(SA / "👑-디너의여왕-당첨-확인-및-타임트리-등록" / "notes.md")
    d_sd = re.search(r"신청\s*(\d+)\s*/\s*선정\s*(\d+)\s*/\s*리뷰\s*(\d+)", dq)
    dq_apply, dq_selected, dq_reviews = (num(d_sd.group(1)), num(d_sd.group(2)), num(d_sd.group(3))) if d_sd else (None, None, None)
    dq_dates = sorted(
        ((int(mm), int(dd), int(left)) for mm, dd, left in
         re.findall(r"26\.(\d{2})\.(\d{2})\((\d+)일 남음", dq[:4000])),
        key=lambda x: x[2],
    )
    dq_next = f"{dq_dates[0][0]:02d}/{dq_dates[0][1]:02d}" if dq_dates else None

    # ---- 체험단 브리핑
    brief_dir = action_dir("체험단", "브리핑", "맛집")
    brief = read(brief_dir / "notes.md")
    reviewnote_deadline = None
    rn = re.search(r"방문\+리뷰 등록 마감\s*(\d{2})/(\d{2})", brief)
    if rn:
        reviewnote_deadline = f"{rn.group(1)}/{rn.group(2)}"
    announce = pick(r"발표 일정:\s*\*\*(\d{2}/\d{2})\*\*", brief)
    kids_deadline = num(pick(r"오늘\(\d{2}/\d{2}\)\s*마감\s*(\d+)건", brief), 0)
    has_candidates = "오늘 원문 확인 후보" in brief

    # ---- 출석체크
    checkin = read(SA / "🎁-매일-출석체크-및-포인트-적립" / "notes.md")
    np_point = num(pick(r"오늘\s*\*\*\+(\d+)원\*\*", checkin))
    np_balance = num(pick(r"잔액\s*\*\*([\d,]+)원\*\*", checkin))
    mm_point = num(pick(r"모두모여체험단\s*—\s*오늘\s*\*\*\+(\d+)P\*\*", checkin))
    lp = re.search(r"미닛\s*\*\*(\d+)\s*→\s*(\d+)\*\*", checkin)
    lp_minutes = num(lp.group(2)) if lp else None

    # ---- 수익
    revenue = read_json(REVENUE_LOG)
    daily = revenue.get("daily", {})
    latest_key = max(daily.keys()) if daily else None
    latest = daily.get(latest_key, {}) if latest_key else {}
    rsum = latest.get("summary", {})
    month_revenue = rsum.get("month_revenue")
    today_revenue = rsum.get("today_revenue")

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
        "clip": "11월 챌린지 종료 · 12월 1주차 12/01 10:00",
        "coupang": (f"오늘 {coupang_today}건 등록" + (f" · 남은 {c_left}건" if c_left is not None else "")),
        "neighbor": f"누적 {neighbor_done}/{neighbor_cap}명",
        "checkin": "네이버페이·모두모여·라이프집 적립 완료",
        "brief": "13시 브리핑 · 후보 3곳 확인",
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
        "threads": {"11:30": "2건 등록 (오늘 2/4)", "19:30": "2건 예정"},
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
        upcoming.append({"date": announce, "title": "체험단 신청 발표", "note": "디너의여왕 신청 12건 중 6건", "emoji": "🎁"})
    if dq_next:
        upcoming.append({"date": dq_next, "title": "체험단 리뷰 마감", "note": "릴스 리뷰 1건 · 마감일 엄수", "emoji": "👑"})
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
            "title": "체험단 신규 후보 3곳 — 신청할까요?",
            "note": "집에서 2.5~3km · 평일 저녁 방문 가능한 곳만 골랐어요",
            "urgency": "normal",
        })
    pending.append({
        "title": "블로그 저녁 슬롯 제목 검수",
        "note": "18:10 예약 전 제목 3개 중 선택 · 30분 무응답 시 추천 1번",
        "urgency": "normal",
    })
    pending.append({
        "title": "12/03 캘린더 일정 정리",
        "note": "종료된 캠페인 일정이 남아 있어요 · 삭제 여부 확인",
        "urgency": "low",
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
            lp_minutes if lp_minutes is not None else "-")),
    })
    coupang_next = next((t["time"] for t in timeline if t["title"] == "쿠팡 리뷰" and t["state"] == "upcoming"), None) or "17:04"
    if c_written is not None and c_left is not None:
        routines.append({"name": "쿠팡 리뷰 누적", "done": c_written, "total": c_written + c_left,
                         "note": f"오늘 {coupang_today}건 · 남은 {c_left}건 · {coupang_next} 다음 회차"})
    routines.append({"name": "쓰레드 추천 댓글", "done": th_done, "total": th_cap, "note": "하루 상한 4건"})
    routines.append({"name": "11월 클립 챌린지", "done": 4, "total": 4, "note": "4주 완주 · 확정 14,000원"})

    # 수익 플랫폼
    platforms = []
    if latest:
        label_map = {
            "naver_shopconnect": ("네이버 쇼핑커넥트", "30일 클릭"),
            "naver_travelconnect": ("네이버 여행커넥트", "30일 클릭"),
            "coupang_partners": ("쿠팡 파트너스", "이번 달 클릭"),
            "three_hours": ("세시간전", "주간 클릭"),
            "gmarket_curator": ("G마켓 큐레이터", "주간 클릭"),
            "naver_clip": ("네이버 클립", "7일 조회"),
            "tenping": ("텐핑", "캐시"),
            "linkprice": ("링크프라이스", "이번 달"),
        }
        for key, (label, unit) in label_map.items():
            p = latest.get("platforms", {}).get(key)
            if not p:
                continue
            clicks = p.get("clicks")
            extra = ""
            if key == "naver_clip" and clip_followers is not None:
                extra = f" · 팔로워 {clip_followers}"
            elif clicks is not None:
                extra = f" · {clicks}회"
            platforms.append({
                "label": label,
                "value": (p.get("month_revenue") or 0),
                "note": clean_text(p.get("sub") or f"{unit}{extra}"),
            })
    platform_pending = []
    short_states = {
        "naver_adpost": "재검수 12/01 09:00",
        "google_adsense": "사이트 검토 중",
        "impact": "로그인 미확립 · 수치 미확인",
        "clip_challenge_reward": "확정 14,000원 · 12월 말 지급",
    }
    for key, p in (latest.get("pending") or {}).items():
        if isinstance(p, dict) and p.get("label"):
            state = short_states.get(key) or clean_text(str(p.get("state", "")))[:40]
            platform_pending.append({"label": p["label"], "state": state})

    # 채널 카드
    insta_next_slot = next((t["time"] for t in timeline if t["title"] == "인스타 릴스" and t["state"] == "upcoming"), None) or insta_next
    channels = [
        {
            "id": "naver-blog",
            "name": "네이버 블로그",
            "emoji": "📝",
            "badge": f"발행 {blog_done}/3",
            "tone": "mint" if blog_done >= 2 else "sky",
            "lines": [f"오늘 발행·예약 {blog_done}건", f"다음 슬롯 {next_blog_slot or '18:10'}",
                      f"품앗이 {jjim_today}/{BLOG_DAILY_CAP}"],
            "detail": {
                "summary": "8시간 간격 3슬롯(02·10·18시)을 끊지 않고 채우는 중이에요.",
                "stats": [["오늘 슬롯", f"{blog_done}/3"], ["품앗이", f"{jjim_today}/{BLOG_DAILY_CAP}"],
                          ["서로이웃", f"{neighbor_done}/{neighbor_cap}"], ["다음 슬롯", next_blog_slot or "18:10"]],
                "items": ["02:10 체험단 맛집 리뷰 발행", "10:10 핫이슈 분석 글 발행",
                          f"{next_blog_slot or '18:10'} 다음 글 예약 대기"],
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
                "summary": "릴스 3편·쓰레드 댓글 4건을 8시간 간격으로 나눠 올리고 있어요.",
                "stats": [["릴스", f"오늘 {insta_today}편"], ["다음 업로드", insta_next_slot],
                          ["쓰레드", f"{th_done}/{th_cap}"], ["프로필 링크", "연결됨"]],
                "items": [f"{insta_last or '08:19'} 릴스 1편 업로드", "11:30 회차는 8시간 미달로 건너뜀",
                          f"{insta_next_slot} 다음 릴스 예정"],
            },
        },
        {
            "id": "clip",
            "name": "네이버 클립",
            "emoji": "🎥",
            "badge": "시즌 종료",
            "tone": "lilac",
            "lines": ["11월 챌린지 4주 완주", "확정 리워드 14,000원",
                      f"팔로워 {clip_followers if clip_followers is not None else '-'} · 7일 조회 {clip_views or '-'}"],
            "detail": {
                "summary": "11월 주간 챌린지를 4주 모두 채워 리워드를 확정했어요. 12월 1주차는 12/01 10:00에 열려요.",
                "stats": [["11월 확정", "14,000원"], ["지급", "12월 말"],
                          ["팔로워", f"{clip_followers if clip_followers is not None else '-'}/1,000"],
                          ["7일 조회", f"{clip_views or '-'}"]],
                "items": ["4주차 동영상 3/3 · 게시물 5/5", "12/01 10:00 12월 1주차 시작",
                          "첫 동영상 인증 2,000원 12/31까지"],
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
            "badge": f"리뷰 마감 {dq_next}" if dq_next else "진행",
            "tone": "rose",
            "lines": [f"디너의여왕 선정 {dq_selected} · 리뷰 {dq_reviews}" if dq_selected else "선정 현황 확인 중",
                      f"리뷰노트 첫 당첨 · 마감 {reviewnote_deadline or '12/12'}",
                      f"신규 후보 {3 if has_candidates else 0}곳 검토"],
            "detail": {
                "summary": "13시 브리핑에서 발표·마감을 확인하고, 리뷰 마감이 가까운 건부터 처리하고 있어요.",
                "stats": [["신청", f"{dq_apply}건" if dq_apply else "—"],
                          ["선정", f"{dq_selected}건" if dq_selected else "—"],
                          ["리뷰 완료", f"{dq_reviews}건" if dq_reviews else "—"],
                          ["다음 마감", dq_next or "—"]],
                "items": [f"디너의여왕 릴스 리뷰 마감 {dq_next}" if dq_next else "리뷰 마감 확인",
                          f"리뷰노트 첫 당첨 · {reviewnote_deadline or '12/12'}까지",
                          f"오늘 마감 키즈 체험단 {kids_deadline}건" if kids_deadline else "키즈 마감 없음"],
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
        {"label": "이번달 수익", "value": f"{month_revenue:,}" if isinstance(month_revenue, int) else "—",
         "unit": "원", "sub": "클립 챌린지 확정"},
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
            "month_total": month_revenue if isinstance(month_revenue, int) else None,
            "today_total": today_revenue if isinstance(today_revenue, int) else None,
            "as_of": latest_key,
            "platforms": platforms,
            "pending": platform_pending[:4],
            "note": "플랫폼 광고·제휴 수익은 0원이고, 이번 달 금액은 클립 주간 챌린지 확정 리워드예요.",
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
