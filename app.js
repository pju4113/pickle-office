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

  /* ── 렌더 ─────────────────────────────── */
  function render(data) {
    state.data = data;
    $("live-text").textContent = `LIVE · ${data.live}`;
    $("hero-tag").textContent = `${data.live} 기준`;
    $("today-label").textContent = `${data.date_label || "오늘"} · 운영 현황`;
    $("greeting").textContent = data.greeting || "오늘도 잘 돌아가고 있어요.";

    renderKpi(data.kpis || []);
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
      .map(
        (k) => `
        <div class="kpi-cell">
          <div class="kpi-label">${esc(k.label)}</div>
          <div class="kpi-value">${esc(k.value)}<small>${esc(k.unit || "")}</small></div>
          <div class="kpi-sub">${esc(k.sub || "")}</div>
        </div>`
      )
      .join("");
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
    strip.innerHTML = `
      <span class="meal-emoji" aria-hidden="true">🍽️</span>
      <span class="meal-text">
        <strong>식비: ${fmt(total)}원</strong>
        <small>방문 완료 식당 체험단 ${cnt}건 · 이번 달 ${month === null ? "—" : fmt(month) + "원"}</small>
      </span>`;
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

    const STATUS_CLASS = { "지급완료": "is-paid", "확정": "is-confirmed", "방문 완료": "is-confirmed", "예정": "is-expected", "검수 대기": "is-review" };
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

    $("revenue").innerHTML = `
      <div class="rev-head">
        <div class="rev-total">${total === null ? "—" : fmt(total)}<small>원</small></div>
        <div class="rev-cap">전체 누적(포인트·상품권 포함)<br>이번 달 ${month === null ? "—" : fmt(month) + "원"} · 오늘 ${today === null ? "—" : fmt(today) + "원"}</div>
      </div>
      ${mealLine}
      <div style="padding-top:8px">${bars}</div>
      ${itemRows ? `<div class="rev-items">${itemRows}</div>` : ""}
      <p class="rev-note">${esc(rev.note || "")}</p>
      ${pending ? `<div class="rev-pending">${pending}</div>` : ""}
    `;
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
  function openSheet(ch) {
    const d = ch.detail || {};
    const stats = (d.stats || [])
      .map(
        ([k, v]) => `<div class="sheet-stat"><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`
      )
      .join("");
    const list = (d.items || []).map((i) => `<li>${esc(i)}</li>`).join("");

    $("sheet-body").innerHTML = `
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
    `;

    $("sheet").hidden = false;
    $("sheet-backdrop").hidden = false;
    requestAnimationFrame(() => {
      $("sheet").classList.add("is-open");
      $("sheet-backdrop").classList.add("is-open");
    });
    document.body.style.overflow = "hidden";
    $("sheet-close").focus({ preventScroll: true });
  }

  function closeSheet() {
    $("sheet").classList.remove("is-open");
    $("sheet-backdrop").classList.remove("is-open");
    document.body.style.overflow = "";
    setTimeout(() => {
      $("sheet").hidden = true;
      $("sheet-backdrop").hidden = true;
    }, 280);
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
  $("sheet-close").addEventListener("click", closeSheet);
  $("sheet-backdrop").addEventListener("click", closeSheet);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("sheet").classList.contains("is-open")) closeSheet();
  });

  load();
  setInterval(() => {
    if (document.visibilityState === "visible" && !$("sheet").classList.contains("is-open")) load();
  }, 5 * 60 * 1000);
})();
