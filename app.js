/* 인천바람 비서실 — status.json 렌더링 */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const fmt = (n) => (typeof n === "number" ? n.toLocaleString("ko-KR") : n);
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const state = { data: null, view: "home" };

  const TONE = {
    mint: "tone-mint",
    sky: "tone-sky",
    peach: "tone-peach",
    lilac: "tone-lilac",
    cream: "tone-cream",
    rose: "tone-rose",
  };

  const STATUS_CLASS = {
    "지급완료": "is-paid",
    "확정": "is-confirmed",
    "방문 완료": "is-confirmed",
    "예정": "is-expected",
    "검수 대기": "is-review",
  };

  // 현금화 가능 영역: 사용 가능(초록) · 확정·지급 대기(보라) · 검수 대기(노랑)
  const CASH_STATUS_CLASS = { usable: "is-paid", pending: "is-confirmed", review: "is-review", expected: "is-expected" };
  const CASH_SHORT = { npay: "네이버페이", three_hours: "세시간전", survey: "설문 패널", momoyeo: "모두모여" };

  const mmdd = (d) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(d || ""));
    return m ? `${Number(m[2])}/${Number(m[3])}` : String(d || "");
  };

  /* ── 렌더 ─────────────────────────────── */
  function render(data) {
    state.data = data;
    $("live-text").textContent = `LIVE · ${data.live}`;
    $("hero-tag").textContent = `${data.live} 기준`;
    $("today-label").textContent = `${data.date_label || "오늘"} · 운영 현황`;
    $("greeting").textContent = data.greeting || "오늘도 잘 돌아가고 있어요.";

    renderKpi(data.kpis || []);
    renderCashTop(data.revenue || {});
    renderChannels(data.channels || []);
    renderTimeline(data.timeline || []);
    renderUpcoming(data.upcoming || []);
    renderRoutines(data.routines || []);
    renderRevenue(data.revenue || {});
    renderMealStrip(data.revenue || {});
    renderPending(data.pending || []);
  }

  function renderKpi(kpis) {
    $("kpi").innerHTML = kpis
      .map((k) => {
        const isRevenue = String(k.label || "").includes("수익");
        const body = `
          <div class="kpi-label">${esc(k.label)}${isRevenue ? `<span class="kpi-chev" aria-hidden="true">›</span>` : ""}</div>
          <div class="kpi-value">${esc(k.value)}<small>${esc(k.unit || "")}</small></div>
          <div class="kpi-sub">${esc(k.sub || "")}</div>`;
        return isRevenue
          ? `<button class="kpi-cell is-link" type="button" data-action="revenue" aria-label="수익 상세 내역 열기">${body}</button>`
          : `<div class="kpi-cell">${body}</div>`;
      })
      .join("");

    const revCard = $("kpi").querySelector('[data-action="revenue"]');
    if (revCard) revCard.addEventListener("click", () => openRevenueSheet());
  }

  function renderCashTop(rev) {
    const btn = $("cash-mini");
    if (!btn) return;
    const c = rev.cashable;
    if (!c || typeof c.total !== "number") {
      btn.hidden = true;
      return;
    }
    const th = c.threehours || {};
    const picks = ["npay", "three_hours", "survey", "momoyeo"]
      .map((id) => (c.items || []).find((it) => it.id === id))
      .filter((it) => it && Number(it.value) > 0);
    const pct = Math.max(0, Math.min(100, Number(th.progress_pct) || 0));
    btn.hidden = false;
    btn.innerHTML = `
      <span class="cash-top">
        <span class="cash-ico" aria-hidden="true">💵</span>
        <span class="cash-title">
          <strong>현금화 가능</strong>
          <small>확정·보유 기준 · 세시간전 예상 ${fmt(Number(th.expected) || 0)}원 별도</small>
        </span>
        <span class="cash-total">${fmt(c.total)}<small>원</small><i class="kpi-chev" aria-hidden="true">›</i></span>
      </span>
      <span class="cash-grid">
        ${picks.map((p) => `<span class="cash-cell"><em>${esc(CASH_SHORT[p.id] || p.label)}</em><b>${fmt(Number(p.value))}<small>원</small></b></span>`).join("")}
      </span>
      ${Number(th.min_withdraw) > 0 ? `
      <span class="cash-prog">
        <span class="cash-prog-head"><span>세시간전 출금</span><b>${fmt(Number(th.withdrawable) || 0)} / ${fmt(Number(th.min_withdraw))}원 · ${pct}%</b></span>
        <span class="cash-prog-track"><span style="width:${pct}%"></span></span>
      </span>` : ""}`;
  }

  function renderChannels(channels) {
    $("channels").innerHTML = channels
      .map(
        (c, i) => `
        <button class="ch-card ${TONE[c.tone] || "tone-sky"}" type="button" data-id="${esc(c.id)}"
                style="animation-delay:${i * 45}ms" aria-label="${esc(c.name)} 상세 보기">
          <div class="ch-top">
            <span class="ch-emoji" aria-hidden="true">${esc(c.emoji || "•")}</span>
            <span class="badge">${esc(c.badge || "")}</span>
          </div>
          <div class="ch-name">${esc(c.name)}</div>
          <ul class="ch-lines">
            ${(c.lines || []).map((l) => `<li>${esc(l)}</li>`).join("")}
          </ul>
          <span class="ch-more">상세 보기 →</span>
        </button>`
      )
      .join("");

    $("channels").querySelectorAll(".ch-card").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ch = state.data?.channels?.find((c) => c.id === btn.dataset.id);
        if (ch) openSheet(ch);
      });
    });
  }

  function renderTimeline(items) {
    const done = items.filter((t) => t.state === "done").length;
    $("timeline-count").textContent = items.length
      ? `${items.length}개 중 ${done}개 완료`
      : "일정 없음";

    let markerAdded = false;
    $("timeline").innerHTML = items
      .map((t, i) => {
        const cls =
          t.state === "done" ? "is-done" : t.state === "skipped" ? "is-skipped" : t.state === "paused" ? "is-paused" : "is-upcoming";
        const chip =
          t.state === "upcoming"
            ? `<span class="chip chip-now">예정</span>`
            : t.state === "skipped"
            ? `<span class="chip chip-later">건너뜀</span>`
            : t.state === "paused"
            ? `<span class="chip chip-later">일시정지</span>`
            : "";
        let prefix = "";
        if (!markerAdded && t.state === "upcoming") {
          markerAdded = true;
          prefix = `<li class="now-marker" aria-hidden="true"><span>지금</span></li>`;
        }
        return `${prefix}
          <li class="tl ${cls}" style="animation-delay:${Math.min(i * 25, 300)}ms">
            <time>${esc(t.time)}</time>
            <span class="tl-dot" aria-hidden="true"></span>
            <div class="tl-body">
              <div class="tl-title">${esc(t.emoji || "")} ${esc(t.title)}${chip}</div>
              <div class="tl-note">${esc(t.note || "")}</div>
            </div>
          </li>`;
      })
      .join("");
  }

  function renderUpcoming(items) {
    $("upcoming").innerHTML = items.length
      ? items
          .map(
            (u, i) => `
        <div class="up-card" style="animation-delay:${i * 40}ms">
          <div class="up-date">${esc(u.date)}</div>
          <div class="up-text">
            <strong>${esc(u.emoji || "")} ${esc(u.title)}</strong>
            <span>${esc(u.note || "")}</span>
          </div>
        </div>`
          )
          .join("")
      : `<div class="up-card"><div class="up-text"><strong>예정된 마감이 없어요</strong><span>오늘은 여유롭게 마무리하면 됩니다.</span></div></div>`;
  }

  function renderRoutines(items) {
    const rates = items.map((r) => (r.total ? Math.min(100, Math.round((r.done / r.total) * 100)) : 0));
    const avg = rates.length ? Math.round(rates.reduce((a, b) => a + b, 0) / rates.length) : 0;
    $("routine-rate").textContent = `평균 ${avg}%`;

    $("routines").innerHTML = items
      .map((r, i) => {
        const pct = r.total ? Math.min(100, Math.round((r.done / r.total) * 100)) : 0;
        return `
        <div class="rt" style="animation-delay:${i * 30}ms">
          <div class="rt-top">
            <span class="rt-name">${esc(r.name)}</span>
            <span class="rt-val">${fmt(r.done)} / ${fmt(r.total)}</span>
          </div>
          <div class="rt-bar"><span class="rt-fill ${pct >= 100 ? "is-full" : ""}" style="width:${pct}%"></span></div>
          <div class="rt-note">${esc(r.note || "")} · ${pct}%</div>
        </div>`;
      })
      .join("");
  }

  function renderMealStrip(rev) {
    const strip = $("meal-strip");
    if (!strip) return;
    const meal = rev.meal || {};
    const total = typeof meal.total === "number" ? meal.total : null;
    if (total === null) {
      strip.hidden = true;
      return;
    }
    const month = typeof meal.month === "number" ? meal.month : null;
    const cnt = meal.count || 0;
    strip.hidden = false;
    strip.setAttribute("aria-label", `식비 ${fmt(total)}원 · 식비 상세 내역 열기`);
    strip.innerHTML = `
      <span class="meal-emoji" aria-hidden="true">🍽️</span>
      <span class="meal-text">
        <strong>식비: ${fmt(total)}원</strong>
        <small>방문 완료 식당 체험단 ${cnt}건 · 이번 달 ${month === null ? "—" : fmt(month) + "원"}</small>
      </span>
      <span class="strip-more" aria-hidden="true">›</span>`;
  }

  function renderRevenue(rev) {
    const total = typeof rev.total === "number" ? rev.total : typeof rev.month_total === "number" ? rev.month_total : null;
    const month = typeof rev.month_total === "number" ? rev.month_total : null;
    const today = typeof rev.today_total === "number" ? rev.today_total : null;
    $("revenue-asof").textContent = rev.as_of ? `${esc(rev.as_of)} 기준` : "";

    const groups = rev.groups || [];
    const items = rev.items || [];
    const platforms = rev.platforms || [];
    const max = Math.max(1, ...(groups.length ? groups.map((g) => Number(g.value) || 0) : platforms.map((p) => Number(p.value) || 0)));

    const barRow = (label, value, note) => {
      const v = Number(value) || 0;
      const w = v > 0 ? Math.max(6, Math.round((v / max) * 100)) : 1.5;
      return `
        <div class="rev-row">
          <span class="rev-label">${esc(label)}</span>
          <span class="rev-track"><span class="rev-bar" style="width:${w}%"></span></span>
          <span class="rev-value ${v > 0 ? "has" : ""}">${v > 0 ? fmt(v) + "원" : "0원"}</span>
        </div>`;
    };

    // 구분별(현금·포인트·상품권) 막대 — 항목이 없으면 예전 플랫폼 막대
    const bars = groups.length
      ? groups.map((g) => barRow(g.label, g.value)).join("")
      : platforms.map((p) => barRow(p.label, p.value)).join("");

    const itemRows = items
      .map(
        (it) => `
        <div class="rev-item">
          <span class="rev-item-label">${esc(it.label)}</span>
          <span class="rev-item-status ${STATUS_CLASS[it.status] || ""}">${esc(it.status || "")}</span>
          <span class="rev-item-value ${Number(it.value) > 0 ? "has" : ""}">${Number(it.value) > 0 ? fmt(Number(it.value)) + "원" : "0원"}</span>
        </div>`
      )
      .join("");

    const pending = (rev.pending || [])
      .map((p) => `<div><b>${esc(p.label)}</b><span>${esc(p.state)}</span></div>`)
      .join("");

    const meal = rev.meal || {};
    const mealTotal = typeof meal.total === "number" ? meal.total : null;
    const mealMonth = typeof meal.month === "number" ? meal.month : null;
    const mealLine = mealTotal === null
      ? ""
      : `<div class="rev-meal">
          <span class="rev-meal-label">식비</span>
          <strong class="rev-meal-value">${fmt(mealTotal)}원</strong>
          <span class="rev-meal-sub">방문 완료 식당 체험단 ${meal.count || 0}건 · 이번 달 ${mealMonth === null ? "—" : fmt(mealMonth) + "원"}</span>
        </div>`;

    const platRows = platforms
      .map(
        (p) => `
        <button class="rev-plat-btn" type="button" data-plat-id="${esc(p.id)}" aria-label="${esc(p.label)} 상세 현황 열기">
          <span class="rev-plat-emoji" aria-hidden="true">${esc(p.emoji || "💼")}</span>
          <span class="rev-plat-info">
            <strong>${esc(p.label)}</strong>
            <small>${esc(p.note || "")}</small>
          </span>
          <span class="rev-plat-val ${Number(p.value) > 0 ? "has" : ""}">${Number(p.value) > 0 ? fmt(Number(p.value)) + "원" : "0원"}</span>
          <span class="rev-plat-chev" aria-hidden="true">›</span>
        </button>`
      )
      .join("");

    const cash = rev.cashable;
    const cashBtn = cash && typeof cash.total === "number"
      ? `<button class="rev-cash" type="button" data-cash-open="1" aria-label="현금화 가능 수익 상세 열기">
          <span class="rev-cash-ico" aria-hidden="true">💵</span>
          <span class="rev-cash-text">
            <strong>현금화 가능 ${fmt(cash.total)}원</strong>
            <small>바로 사용 ${fmt(Number(cash.usable_total) || 0)} · 확정·지급 대기 ${fmt(Number(cash.pending_total) || 0)} · 탭하면 상세</small>
          </span>
          <span class="strip-more" aria-hidden="true">›</span>
        </button>`
      : "";

    $("revenue").innerHTML = `
      ${cashBtn}
      <div class="rev-head">
        <div class="rev-total">${total === null ? "—" : fmt(total)}<small>원</small></div>
        <div class="rev-cap">전체 누적(포인트·상품권·식비 포함)<br>이번 달 ${month === null ? "—" : fmt(month) + "원"} · 오늘 ${today === null ? "—" : fmt(today) + "원"}</div>
      </div>
      ${mealLine}
      <div style="padding-top:8px">${bars}</div>
      ${platRows ? `<div class="rev-plat-sec"><div class="rev-plat-head"><span>플랫폼별 누적 현황</span><small>클릭하면 상세</small></div><div class="rev-plat-list">${platRows}</div></div>` : ""}
      ${itemRows ? `<div class="rev-items">${itemRows}</div>` : ""}
      <p class="rev-note">${esc(rev.note || "")}</p>
      ${pending ? `<div class="rev-pending">${pending}</div>` : ""}
    `;

    $("revenue").querySelectorAll(".rev-plat-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = platforms.find((x) => x.id === btn.dataset.platId);
        if (p) openPlatformSheet(p, { fromRevenueSheet: false });
      });
    });
    $("revenue").querySelectorAll("[data-cash-open]").forEach((btn) => {
      btn.addEventListener("click", () => openCashableSheet());
    });
  }

  function renderPending(items) {
    $("pending-count").textContent = items.length ? `${items.length}건` : "없음";
    $("pending").innerHTML = items.length
      ? items
          .map(
            (p) => `
        <div class="pd ${p.urgency === "high" ? "is-high" : p.urgency === "normal" ? "is-normal" : ""}">
          <span class="pd-dot" aria-hidden="true"></span>
          <div>
            <strong>${esc(p.title)}</strong>
            <span>${esc(p.note || "")}</span>
          </div>
        </div>`
          )
          .join("")
      : `<div class="pd"><span class="pd-dot"></span><div><strong>지금 결정할 일이 없어요</strong><span>새로 확인할 항목이 생기면 여기에 모아둘게요.</span></div></div>`;
  }

  /* ── 바텀시트 ─────────────────────────── */
  let sheetPushed = false;

  function presentSheet(html) {
    $("sheet-body").innerHTML = html;
    $("sheet").hidden = false;
    $("sheet-backdrop").hidden = false;
    $("sheet-scroll").scrollTop = 0;
    requestAnimationFrame(() => {
      $("sheet").classList.add("is-open");
      $("sheet-backdrop").classList.add("is-open");
    });
    document.body.style.overflow = "hidden";
    $("sheet-close").focus({ preventScroll: true });

    // 뒤로가기(제스처·버튼)로 시트만 닫히도록 히스토리 한 칸 추가
    if (!sheetPushed) {
      try {
        history.pushState({ officeSheet: true }, "");
        sheetPushed = true;
      } catch (e) {
        sheetPushed = false;
      }
    }
  }

  function hideSheet(goBack) {
    const wasOpen = $("sheet").classList.contains("is-open");
    $("sheet").classList.remove("is-open");
    $("sheet-backdrop").classList.remove("is-open");
    document.body.style.overflow = "";
    setTimeout(() => {
      $("sheet").hidden = true;
      $("sheet-backdrop").hidden = true;
    }, 280);

    if (sheetPushed) {
      sheetPushed = false;
      if (goBack && wasOpen) history.back();
    }
  }

  function openSheet(ch) {
    const d = ch.detail || {};
    const stats = (d.stats || [])
      .map(
        ([k, v]) => `<div class="sheet-stat"><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`
      )
      .join("");
    const list = (d.items || []).map((i) => `<li>${esc(i)}</li>`).join("");

    presentSheet(`
      <div class="sheet-head">
        <span class="sheet-emoji" aria-hidden="true">${esc(ch.emoji || "•")}</span>
        <div>
          <h3 id="sheet-title">${esc(ch.name)}</h3>
          <div class="sheet-sub">${esc(ch.badge || "")}</div>
        </div>
      </div>
      <p class="sheet-summary">${esc(d.summary || "")}</p>
      ${stats ? `<div class="sheet-stats">${stats}</div>` : ""}
      ${list ? `<ul class="sheet-list">${list}</ul>` : ""}
      <div class="sheet-foot">status.json · ${esc(state.data?.live || "")}</div>
    `);
  }

  /* ── 수익 상세 시트 ───────────────────── */
  function sheetLine(label, value, noteHtml, statusHtml) {
    return `
      <div class="rv-line">
        <div class="rv-line-top">
          <span class="rv-line-label">${esc(label)}</span>
          <span class="rv-line-value">${value}</span>
        </div>
        ${noteHtml || statusHtml ? `<p class="rv-line-note">${statusHtml || ""}${noteHtml ? `<span>${esc(noteHtml)}</span>` : ""}</p>` : ""}
      </div>`;
  }

  function openRevenueSheet(opts = {}) {
    const rev = state.data?.revenue || {};
    const groups = rev.groups || [];
    const items = rev.items || [];
    const platforms = rev.platforms || [];
    const meal = rev.meal || {};
    const mealItems = Array.isArray(meal.items) ? meal.items : [];

    const total = typeof rev.total === "number" ? rev.total : typeof rev.month_total === "number" ? rev.month_total : null;
    const month = typeof rev.month_total === "number" ? rev.month_total : null;
    const today = typeof rev.today_total === "number" ? rev.today_total : null;
    const mealTotal = typeof meal.total === "number" ? meal.total : null;
    const mealMonth = typeof meal.month === "number" ? meal.month : null;

    const max = Math.max(1, ...groups.map((g) => Number(g.value) || 0));
    const bars = groups
      .map((g) => {
        const v = Number(g.value) || 0;
        const w = v > 0 ? Math.max(6, Math.round((v / max) * 100)) : 1.5;
        return `
        <div class="rev-row">
          <span class="rev-label">${esc(g.label)}</span>
          <span class="rev-track"><span class="rev-bar" style="width:${w}%"></span></span>
          <span class="rev-value ${v > 0 ? "has" : ""}">${v > 0 ? fmt(v) + "원" : "0원"}</span>
        </div>`;
      })
      .join("");

    // 건별 내역 — kind 별로 묶어서
    const KIND_ORDER = ["cash", "point", "voucher", "usage", "meal"];
    const byKind = {};
    items.forEach((it) => {
      const k = it.kind || "cash";
      (byKind[k] = byKind[k] || []).push(it);
    });
    const groupOf = (k) => groups.find((g) => g.key === k);

    const sections = KIND_ORDER.filter((k) => k !== "meal" && (byKind[k] || []).length)
      .map((k) => {
        const g = groupOf(k);
        const sum = byKind[k].reduce((a, b) => a + (Number(b.value) || 0), 0);
        const rows = byKind[k]
          .map((it) => {
            const v = Number(it.value) || 0;
            const badge = it.status
              ? `<span class="rev-item-status ${STATUS_CLASS[it.status] || ""}">${esc(it.status)}</span>`
              : "";
            return sheetLine(it.label, v > 0 ? fmt(v) + "원" : "—", it.note || "", badge);
          })
          .join("");
        return `
        <div class="rv-sec" data-rv-sec="${k}">
          <div class="rv-sec-head">
            <span>${esc(g?.label || k)} <em>${byKind[k].length}건</em></span>
            <strong>${fmt(g?.value ?? sum)}원</strong>
          </div>
          ${rows}
        </div>`;
      });

    // 식비 — 방문 완료 식당 체험단
    const mealRowsSrc = mealItems.length ? mealItems : byKind.meal || [];
    if (mealTotal !== null || mealRowsSrc.length) {
      const rows = mealRowsSrc
        .map((m) => {
          const meta = [mmdd(m.date), m.platform, m.detail].filter(Boolean).join(" · ");
          return sheetLine(m.name || m.label || "", typeof m.value === "number" ? fmt(m.value) + "원" : "", meta, "");
        })
        .join("");
      sections.push(`
        <div class="rv-sec is-meal" data-rv-sec="meal">
          <div class="rv-sec-head">
            <span>식비(식당 체험단) <em>${fmt(meal.count ?? mealRowsSrc.length)}건</em></span>
            <strong>${mealTotal === null ? "—" : fmt(mealTotal) + "원"}</strong>
          </div>
          <p class="rv-sec-note">방문을 마친 식사권 금액만 합산 · 이번 달 ${mealMonth === null ? "—" : fmt(mealMonth) + "원"}</p>
          ${rows}
        </div>`);
    }

    // 채널별 실적 (클릭하면 플랫폼 상세 시트)
    const platformSec = platforms.length
      ? `<div class="rv-sec" data-rv-sec="platforms">
          <div class="rv-sec-head"><span>플랫폼별 누적 현황 <em>${platforms.length}곳 · 탭하여 상세</em></span></div>
          <div class="rv-plat-list">
          ${platforms
            .map((p) => {
              const v = Number(p.value) || 0;
              return `
              <button class="rv-plat-btn" type="button" data-plat-id="${esc(p.id)}" aria-label="${esc(p.label)} 상세 열기">
                <span class="rv-plat-emoji" aria-hidden="true">${esc(p.emoji || "💼")}</span>
                <span class="rv-plat-info">
                  <strong>${esc(p.label)}</strong>
                  <small>${esc(p.note || "")}</small>
                </span>
                <span class="rv-plat-val ${v > 0 ? "has" : ""}">${v > 0 ? fmt(v) + "원" : "0원"}</span>
                <span class="rv-plat-chev" aria-hidden="true">›</span>
              </button>`;
            })
            .join("")}
          </div>
        </div>`
      : "";

    // 아직 집계 전
    const pendSec = (rev.pending || []).length
      ? `<div class="rv-sec">
          <div class="rv-sec-head"><span>아직 집계 전</span></div>
          ${(rev.pending || [])
            .map((p) => `<div class="rv-pend"><b>${esc(p.label)}</b><span>${esc(p.state)}</span></div>`)
            .join("")}
        </div>`
      : "";

    // 현금화 가능 요약으로 바로가기
    const cash = rev.cashable;
    const cashLink = cash && typeof cash.total === "number"
      ? `<button class="rv-cash-link" type="button" data-rv-cash="1" aria-label="현금화 가능 수익 상세 열기">
          <span>💵 현금화 가능 수익</span>
          <strong>${fmt(cash.total)}원 ›</strong>
        </button>`
      : "";

    presentSheet(`
      <div class="sheet-head">
        <span class="sheet-emoji rv-emoji" aria-hidden="true">💰</span>
        <div>
          <h3 id="sheet-title">수익 상세</h3>
          <div class="sheet-sub">${esc(rev.as_of || state.data?.live || "")} 기준 · 피클을 거쳐 들어온 수익 전체</div>
        </div>
      </div>

      <div class="rv-hero">
        <span class="rv-hero-label">전체 누적</span>
        <div class="rv-hero-value">${total === null ? "—" : fmt(total)}<small>원</small></div>
        <p class="rv-hero-sub">현금·포인트·상품권·식비 포함</p>
      </div>

      <div class="rv-3up">
        <div class="rv-cell"><span>이번 달</span><strong>${month === null ? "—" : fmt(month)}<small>원</small></strong></div>
        <div class="rv-cell"><span>오늘</span><strong>${today === null ? "—" : fmt(today)}<small>원</small></strong></div>
        ${
          mealTotal === null
            ? ""
            : `<button class="rv-cell is-meal" type="button" data-rv-jump="meal" aria-label="식비 상세 내역으로 이동">
                <span>식비 · ${fmt(meal.count || 0)}건<i class="rv-cell-chev" aria-hidden="true">›</i></span>
                <strong>${fmt(mealTotal)}<small>원</small></strong>
              </button>`
        }
      </div>

      ${cashLink}

      ${groups.length ? `<div class="rv-block"><div class="rv-block-head">구분별</div>${bars}</div>` : ""}
      ${sections.join("")}
      ${platformSec}
      ${pendSec}
      <button class="rv-more" type="button" data-rv-go="check">체크 탭 수익 현황에서 전체 보기 →</button>
      <div class="sheet-foot">status.json · ${esc(state.data?.live || "")}</div>
    `);

    const sheet = $("sheet");
    sheet.querySelectorAll("[data-rv-jump], [data-rv-go]").forEach((el) => {
      el.addEventListener("click", () => {
        if (el.dataset.rvGo === "check") {
          goToRevenue();
          return;
        }
        const target = sheet.querySelector(`[data-rv-sec="${el.dataset.rvJump}"]`);
        if (target) scrollInsideSheet(target);
      });
    });

    sheet.querySelectorAll(".rv-plat-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = platforms.find((x) => x.id === btn.dataset.platId);
        if (p) openPlatformSheet(p, { fromRevenueSheet: true });
      });
    });

    sheet.querySelectorAll("[data-rv-cash]").forEach((el) => {
      el.addEventListener("click", () => openCashableSheet());
    });

    if (opts.focus === "meal") {
      const target = sheet.querySelector('[data-rv-sec="meal"]');
      if (target) setTimeout(() => scrollInsideSheet(target, true), 340);
    }
  }

  function openPlatformSheet(p, opts = {}) {
    const val = Number(p.value) || 0;
    const stats = (p.stats || [])
      .map(([k, v]) => `<div class="rv-cell"><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`)
      .join("");
    const entries = (p.entries || [])
      .map((it) => {
        const v = Number(it.value) || 0;
        const badge = it.status
          ? `<span class="rev-item-status ${STATUS_CLASS[it.status] || ""}">${esc(it.status)}</span>`
          : "";
        return sheetLine(it.label, v > 0 ? fmt(v) + "원" : "—", it.note || "", badge);
      })
      .join("");

    presentSheet(`
      <div class="sheet-head">
        <span class="sheet-emoji rv-emoji" aria-hidden="true">${esc(p.emoji || "💼")}</span>
        <div>
          <h3 id="sheet-title">${esc(p.label)}</h3>
          <div class="sheet-sub">${esc(p.category || "플랫폼")} · ${esc(p.status || "")}</div>
        </div>
      </div>

      <div class="rv-hero">
        <span class="rv-hero-label">플랫폼 누적 수익</span>
        <div class="rv-hero-value">${fmt(val)}<small>원</small></div>
        <p class="rv-hero-sub">${esc(p.note || "")}</p>
      </div>

      ${stats ? `<div class="rv-3up">${stats}</div>` : ""}

      ${p.detail_note ? `<div class="rv-sec"><div class="rv-sec-head"><span>현재 상태</span></div><p class="rv-sec-note" style="margin-top:6px;font-size:11.5px;line-height:1.5;color:var(--ink-soft)">${esc(p.detail_note)}</p></div>` : ""}

      <div class="rv-sec">
        <div class="rv-sec-head"><span>상세 내역 <em>${(p.entries || []).length}건</em></span><strong>${fmt(val)}원</strong></div>
        ${entries || `<p class="rv-sec-note" style="margin-top:6px">아직 집계된 수익 내역이 없어요.</p>`}
      </div>

      ${opts.fromRevenueSheet
        ? `<button class="rv-more" type="button" data-plat-back="1">← 전체 수익 상세로 돌아가기</button>`
        : `<button class="rv-more" type="button" data-plat-all="1">전체 수익 상세 보기 →</button>`}
      <div class="sheet-foot">status.json · ${esc(state.data?.live || "")}</div>
    `);

    const sheet = $("sheet");
    const backBtn = sheet.querySelector("[data-plat-back]");
    if (backBtn) backBtn.addEventListener("click", () => openRevenueSheet());
    const allBtn = sheet.querySelector("[data-plat-all]");
    if (allBtn) allBtn.addEventListener("click", () => openRevenueSheet());
  }

  /* ── 현금화 가능 상세 시트 ─────────────── */
  function openCashableSheet() {
    const c = state.data?.revenue?.cashable;
    if (!c) return;
    const th = c.threehours || {};
    const items = c.items || [];
    const usable = items.filter((it) => it.status_key === "usable");
    const pending = items.filter((it) => it.status_key !== "usable");
    const pct = Math.max(0, Math.min(100, Number(th.progress_pct) || 0));

    const row = (it) => {
      const v = Number(it.value) || 0;
      const cls = CASH_STATUS_CLASS[it.status_key] || "";
      const panels = Array.isArray(it.panels) && it.panels.length
        ? `<details class="cs-panels">
            <summary>패널 ${it.panels.length}곳 보유 내역 보기</summary>
            <div class="cs-panel-list">
              ${it.panels.map((p) => `<div><span>${esc(p.name)}${p.note ? ` <em>${esc(p.note)}</em>` : ""}</span><b>${fmt(p.value)}${esc(p.unit || "P")}</b></div>`).join("")}
            </div>
          </details>`
        : "";
      return `
        <div class="rv-line">
          <div class="rv-line-top">
            <span class="rv-line-label">${esc(it.emoji || "")} ${esc(it.label)}</span>
            <span class="rv-line-value">${fmt(v)}원</span>
          </div>
          <p class="rv-line-note">
            <span class="rev-item-status ${cls}">${esc(it.status || "")}</span>
            ${it.note ? `<span>${esc(it.note)}</span>` : ""}
          </p>
          ${panels}
        </div>`;
    };

    const expRows = (c.expected || []).map(row).join("");
    const noncashRows = (c.noncash || [])
      .map(
        (it) => `
        <div class="rv-line">
          <div class="rv-line-top">
            <span class="rv-line-label">${esc(it.emoji || "")} ${esc(it.label)}</span>
            <span class="rv-line-value">${fmt(Number(it.value) || 0)}원</span>
          </div>
          ${it.note ? `<p class="rv-line-note"><span>${esc(it.note)}</span></p>` : ""}
        </div>`
      )
      .join("");

    presentSheet(`
      <div class="sheet-head">
        <span class="sheet-emoji cs-emoji" aria-hidden="true">💵</span>
        <div>
          <h3 id="sheet-title">현금화 가능 수익</h3>
          <div class="sheet-sub">${esc(c.as_of || state.data?.live || "")} 기준 · 실제로 현금·포인트·상품권으로 받을 수 있는 것</div>
        </div>
      </div>

      <div class="rv-hero cs-hero">
        <span class="rv-hero-label">현금화 가능 합계</span>
        <div class="rv-hero-value">${fmt(c.total)}<small>원</small></div>
        <p class="rv-hero-sub">바로 사용 ${fmt(Number(c.usable_total) || 0)}원 + 확정·지급 대기 ${fmt(Number(c.pending_total) || 0)}원</p>
      </div>

      <div class="rv-3up">
        <div class="rv-cell"><span>바로 사용 가능</span><strong>${fmt(Number(c.usable_total) || 0)}<small>원</small></strong></div>
        <div class="rv-cell"><span>확정·지급 대기</span><strong>${fmt(Number(c.pending_total) || 0)}<small>원</small></strong></div>
        <button class="rv-cell is-noncash" type="button" data-cs-jump="noncash" aria-label="비현금성 항목으로 이동">
          <span>비현금(제외) <i class="rv-cell-chev" aria-hidden="true">›</i></span>
          <strong>${fmt(Number(c.noncash_total) || 0)}<small>원</small></strong>
        </button>
      </div>

      <div class="rv-sec cs-trip">
        <div class="rv-sec-head"><span>세시간전 출금 진행 <em>최소 ${fmt(Number(th.min_withdraw) || 0)}원</em></span><strong>${pct}%</strong></div>
        <div class="cs-prog"><span style="width:${pct}%"></span></div>
        <div class="cs-trip-grid">
          <div><span>확정 · 출금 가능</span><strong>${fmt(Number(th.withdrawable) || 0)}원</strong></div>
          <div><span>지급 대기</span><strong>${fmt(Number(th.pending) || 0)}원</strong></div>
          <div><span>예상 · 합계 제외</span><strong>${fmt(Number(th.expected) || 0)}원</strong></div>
        </div>
        <p class="rv-sec-note">${Number(th.remaining) > 0 ? `출금까지 ${fmt(Number(th.remaining))}원 남음` : "출금 신청 가능"}${th.cycle ? ` · ${esc(th.cycle)}` : ""}</p>
      </div>

      <div class="rv-sec" data-cs-sec="usable">
        <div class="rv-sec-head"><span>지금 사용 가능 <em>${usable.length}곳</em></span><strong>${fmt(Number(c.usable_total) || 0)}원</strong></div>
        ${usable.map(row).join("")}
      </div>

      <div class="rv-sec" data-cs-sec="pending">
        <div class="rv-sec-head"><span>확정·지급 대기 <em>${pending.length}건</em></span><strong>${fmt(Number(c.pending_total) || 0)}원</strong></div>
        ${pending.map(row).join("")}
      </div>

      ${expRows ? `<div class="rv-sec" data-cs-sec="expected">
        <div class="rv-sec-head"><span>예상 (합계 제외) <em>${(c.expected || []).length}건</em></span><strong>${fmt(Number(c.expected_total) || 0)}원</strong></div>
        ${expRows}
      </div>` : ""}

      <div class="rv-sec cs-noncash" data-cs-sec="noncash">
        <div class="rv-sec-head"><span>비현금성 (합계 제외) <em>${(c.noncash || []).length}건</em></span><strong>${fmt(Number(c.noncash_total) || 0)}원</strong></div>
        <p class="rv-sec-note">식비·제공 내역, 응모 전용 포인트처럼 현금화할 수 없는 항목이에요.</p>
        ${noncashRows}
      </div>

      <p class="rev-note">${esc(c.note || "")}</p>
      <button class="rv-more" type="button" data-cs-rev="1">← 전체 누적 수익 상세 보기</button>
      <div class="sheet-foot">status.json · ${esc(state.data?.live || "")}</div>
    `);

    const sheet = $("sheet");
    sheet.querySelectorAll("[data-cs-rev]").forEach((el) => {
      el.addEventListener("click", () => openRevenueSheet());
    });
    sheet.querySelectorAll("[data-cs-jump]").forEach((el) => {
      el.addEventListener("click", () => {
        const target = sheet.querySelector(`[data-cs-sec="${el.dataset.csJump}"]`);
        if (target) scrollInsideSheet(target);
      });
    });
  }

  function scrollInsideSheet(el, flash) {
    const box = $("sheet-scroll");
    const head = $("sheet-body").querySelector(".sheet-head");
    const off = head ? head.offsetHeight + 8 : 16;
    const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop - off;
    box.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
    if (flash) {
      el.classList.remove("is-flash");
      void el.offsetWidth;
      el.classList.add("is-flash");
    }
  }

  function goToRevenue() {
    hideSheet(true);
    switchView("check");
    setTimeout(() => {
      const target = $("revenue");
      if (!target) return;
      const bar = document.querySelector(".topbar");
      const off = (bar ? bar.offsetHeight : 0) + 10;
      const y = target.getBoundingClientRect().top + window.scrollY - off;
      window.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
    }, 380);
  }

  /* ── 탭 ───────────────────────────────── */
  function switchView(view) {
    state.view = view;
    document.querySelectorAll(".view").forEach((v) => {
      v.hidden = v.id !== `view-${view}`;
    });
    document.querySelectorAll(".tab").forEach((t) => {
      const on = t.dataset.view === view;
      t.classList.toggle("is-active", on);
      t.setAttribute("aria-selected", String(on));
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ── 데이터 로드 ──────────────────────── */
  async function load() {
    $("live").classList.add("is-loading");
    try {
      const res = await fetch(`status.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      render(data);
      const old = document.querySelector(".load-error");
      if (old) old.remove();
    } catch (err) {
      showError(err);
    } finally {
      $("live").classList.remove("is-loading");
    }
  }

  function showError(err) {
    const host = $("channels");
    const box = document.createElement("div");
    box.className = "load-error";
    box.innerHTML = `현황을 불러오지 못했어요.<br><span style="font-size:10px;color:#a8a394">${esc(
      err?.message || err
    )}</span><br><button type="button">다시 시도</button>`;
    box.querySelector("button").addEventListener("click", () => {
      box.remove();
      load();
    });
    const old = document.querySelector(".load-error");
    if (old) old.remove();
    host.parentNode.insertBefore(box, host);
    $("greeting").textContent = "잠시 후 다시 시도해 주세요.";
  }

  /* ── 초기화 ───────────────────────────── */
  document.querySelectorAll(".tab").forEach((t) => {
    t.addEventListener("click", () => switchView(t.dataset.view));
  });
  $("live").addEventListener("click", load);
  $("cash-mini").addEventListener("click", () => openCashableSheet());
  $("meal-strip").addEventListener("click", () => openRevenueSheet({ focus: "meal" }));
  $("sheet-close").addEventListener("click", () => hideSheet(true));
  $("sheet-backdrop").addEventListener("click", () => hideSheet(true));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("sheet").classList.contains("is-open")) hideSheet(true);
  });
  window.addEventListener("popstate", () => {
    if ($("sheet").classList.contains("is-open")) hideSheet(false);
  });

  load();
  setInterval(() => {
    if (document.visibilityState === "visible" && !$("sheet").classList.contains("is-open")) load();
  }, 5 * 60 * 1000);
})();
