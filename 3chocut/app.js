/* ══════════════════════════════════════════════════════════════
   3초컷 — 3초 타임어택 상식 퀴즈 (프로토타입 v0.2)
   · 문제 데이터: questions.json (같은 스키마로 교체 가능)
   · 규칙: 문제당 3초 → 클릭/터치 또는 3초 경과 → 정답 0.8초 반짝 → 즉시 다음 문제
   · v0.2: 마지막 1초 긴박 연출(타이머 바 빨간 점멸·화면 테두리 펄스·숫자 1 확대·틱 사운드·진동),
           오답/시간초과는 짧은 붉은 플래시 + 비프음 후 정답 0.8초 표시
   · 보기 순서는 매 문제 무작위로 섞는다(뮤즈 확정 샘플 포함).
   ══════════════════════════════════════════════════════════════ */
(() => {
  'use strict';

  /* ───────────── 설정 ───────────── */
  const TIME_LIMIT_MS = 3000;   // 문제당 순수 답변 시간
  const REVEAL_MS = 800;        // 정답 반짝 후 다음 문제까지
  const URGENT_MS = 1000;       // 마지막 1초 긴박 연출 시작
  const BAD_FLASH_MS = 260;     // 오답·시간초과 붉은 플래시 길이(0.2~0.3초)
  const PRE_COUNT_MS = 700;     // 시작 전 3·2·1 한 비트
  const GO_MS = 450;            // "GO!" 표시 시간
  const SHARE_URL = 'https://pju4113.github.io/pickle-office/3chocut/';
  const LS_BOARD = '3chocut.leaderboard.v1';
  const LS_NICK = '3chocut.nickname.v1';
  const LS_CLIENT = '3chocut.client.v1';
  const MAX_NICK = 12;

  const $ = (id) => document.getElementById(id);

  /* ───────────── 상태 ───────────── */
  const state = {
    bank: null,
    loadPromise: null,
    count: 0,
    questions: [],
    index: 0,
    correct: 0,
    tapTimes: [],
    results: [],
    phase: 'idle',          // idle | countdown | answering | revealing | result
    timers: [],
    rafId: 0,
    qShownAt: 0,
    deadline: 0,
    lastTickSec: 0,
    urgent: false,          // 마지막 1초 연출 진입 여부
    order: [0, 1, 2],       // 표시 순서 → 원본 보기 인덱스
    displayAnswer: 0,
    runStart: 0,
    runEnd: 0,
    run: null,
  };

  /* ───────────── 사운드 (아주 작게) ───────────── */
  let audioCtx = null;
  function initAudio() {
    try {
      if (!audioCtx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (AC) audioCtx = new AC();
      }
      if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume();
    } catch (_) { /* 사운드 미지원 무시 */ }
  }
  function beep(freq, dur, type = 'sine', gain = 0.035, delay = 0) {
    if (!audioCtx) return;
    try {
      const t0 = audioCtx.currentTime + delay;
      const osc = audioCtx.createOscillator();
      const g = audioCtx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, t0);
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(gain, t0 + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      osc.connect(g);
      g.connect(audioCtx.destination);
      osc.start(t0);
      osc.stop(t0 + dur + 0.03);
    } catch (_) { /* 무시 */ }
  }
  const sfx = {
    count:   () => beep(540, 0.08, 'triangle', 0.03),
    go:      () => { beep(680, 0.09, 'triangle', 0.035); beep(1020, 0.16, 'triangle', 0.035, 0.075); },
    tick:    () => beep(920, 0.04, 'square', 0.016),
    urgent:  () => { beep(1320, 0.045, 'square', 0.032); beep(1320, 0.045, 'square', 0.032, 0.085); },
    correct: () => { beep(784, 0.09, 'sine', 0.04); beep(1175, 0.16, 'sine', 0.04, 0.07); },
    wrong:   () => beep(170, 0.18, 'sawtooth', 0.028),
    timeout: () => beep(230, 0.16, 'square', 0.026),
  };
  function vibrate(pattern) {
    try { if (navigator.vibrate) navigator.vibrate(pattern); } catch (_) { /* 무시 */ }
  }

  /* ───────────── 타이머 유틸 ───────────── */
  function later(fn, ms) {
    const id = setTimeout(fn, ms);
    state.timers.push(id);
    return id;
  }
  function clearRaf() {
    if (state.rafId) { cancelAnimationFrame(state.rafId); state.rafId = 0; }
  }
  function clearAllTimers() {
    state.timers.forEach((id) => clearTimeout(id));
    state.timers = [];
    clearRaf();
  }

  /* ───────────── 화면 전환 ───────────── */
  function showScreen(name) {
    document.querySelectorAll('.screen').forEach((s) => s.classList.remove('is-active'));
    const target = $('screen-' + name);
    if (target) target.classList.add('is-active');
    document.body.dataset.screen = name;
  }

  /* ───────────── 토스트 ───────────── */
  let toastTimer = 0;
  function toast(msg, ms = 2200) {
    const t = $('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), ms);
  }

  /* ───────────── 문제 은행 로드 ───────────── */
  function setBankStatus(text) {
    const el = $('bankStatus');
    if (el) el.textContent = text;
  }
  function validateBank(data) {
    if (!data || !Array.isArray(data.questions) || data.questions.length === 0) {
      throw new Error('questions.json 형식이 올바르지 않습니다.');
    }
    data.questions.forEach((q, i) => {
      if (
        typeof q.q !== 'string' ||
        !Array.isArray(q.choices) || q.choices.length !== 3 ||
        !Number.isInteger(q.answer) || q.answer < 0 || q.answer > 2
      ) {
        throw new Error(`문제 ${i + 1} 형식 오류`);
      }
    });
    return data;
  }
  function loadBankOnce() {
    if (state.bank) return Promise.resolve(state.bank);
    if (state.loadPromise) return state.loadPromise;
    state.loadPromise = fetch('questions.json', { cache: 'no-cache' })
      .then((res) => {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(validateBank)
      .then((data) => {
        state.bank = data;
        const n = data.questions.length;
        setBankStatus(`상식 문제 ${n}개 준비 완료 · 20 / 50 / 100문제`);
        return data;
      })
      .catch((err) => {
        state.loadPromise = null;
        setBankStatus('문제를 불러오지 못했어요. 새로고침하거나 잠시 후 다시 눌러 주세요.');
        throw err;
      });
    return state.loadPromise;
  }

  /* ───────────── 게임 시작 ───────────── */
  function startRun(count) {
    clearAllTimers();
    state.count = count;
    state.questions = state.bank.questions.slice(0, count);
    state.index = 0;
    state.correct = 0;
    state.tapTimes = [];
    state.results = [];
    state.run = null;
    state.phase = 'countdown';

    $('cdSub').textContent = `${count}문제 · 3초 타임어택`;
    const numEl = $('cdNum');
    numEl.textContent = '3';
    numEl.classList.remove('pop');
    showScreen('countdown');
    window.scrollTo(0, 0);
    runPreCountdown();
  }

  function popCountdown(text) {
    const numEl = $('cdNum');
    numEl.textContent = text;
    numEl.classList.remove('pop');
    void numEl.offsetWidth; // 애니메이션 재시작
    numEl.classList.add('pop');
  }

  function runPreCountdown() {
    popCountdown('3'); sfx.count();
    later(() => { popCountdown('2'); sfx.count(); }, PRE_COUNT_MS);
    later(() => { popCountdown('1'); sfx.count(); }, PRE_COUNT_MS * 2);
    later(() => { popCountdown('GO!'); sfx.go(); }, PRE_COUNT_MS * 3);
    later(beginQuiz, PRE_COUNT_MS * 3 + GO_MS);
  }

  function beginQuiz() {
    state.runStart = performance.now();
    state.index = 0;
    showScreen('quiz');
    window.scrollTo(0, 0);
    showQuestion();
  }

  /* ───────────── 보기 순서 섞기 ───────────── */
  function shuffleOrder() {
    const a = [0, 1, 2];
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const t = a[i]; a[i] = a[j]; a[j] = t;
    }
    return a;
  }

  /* ───────────── 문제 표시 ───────────── */
  function showQuestion() {
    clearRaf();
    const q = state.questions[state.index];
    if (!q) { finishRun(); return; }

    // 보기 순서를 매 문제 무작위로 섞는다 (뮤즈 확정 샘플 포함)
    state.order = shuffleOrder();
    state.displayAnswer = state.order.indexOf(q.answer);
    state.phase = 'answering';

    $('qIndex').textContent = String(state.index + 1);
    $('qTotal').textContent = String(state.count);
    $('setBadge').textContent = `${state.count}문제`;
    $('progressFill').style.transform = `scaleX(${(state.index / state.count).toFixed(4)})`;

    const v = $('verdict');
    v.className = 'verdict';
    v.textContent = '';

    const qEl = $('questionText');
    qEl.textContent = q.q;
    qEl.classList.remove('enter');
    void qEl.offsetWidth;
    qEl.classList.add('enter');

    const wrap = $('choices');
    wrap.innerHTML = '';
    state.order.forEach((origIdx, displayIdx) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'choice';
      b.dataset.idx = String(displayIdx);

      const k = document.createElement('span');
      k.className = 'key';
      k.textContent = 'ABC'[displayIdx];

      const l = document.createElement('span');
      l.className = 'label';
      l.textContent = q.choices[origIdx];

      b.append(k, l);
      wrap.appendChild(b);
    });

    const timerNum = $('timerNum');
    timerNum.classList.remove('is-frozen', 'is-urgent');
    $('timerWrap').classList.remove('is-low', 'is-final');
    const quizScreen = $('screen-quiz');
    quizScreen.classList.remove('is-urgent', 'flash-bad');

    state.qShownAt = performance.now();
    state.deadline = state.qShownAt + TIME_LIMIT_MS;
    state.lastTickSec = 3;
    state.urgent = false;
    paintTimer(TIME_LIMIT_MS);
    state.rafId = requestAnimationFrame(timerFrame);
  }

  /* ───────────── 3초 타이머 ───────────── */
  function paintTimer(remain) {
    const ratio = Math.max(0, Math.min(1, remain / TIME_LIMIT_MS));
    $('timerFill').style.transform = `scaleX(${ratio.toFixed(4)})`;
    const urgent = remain > 0 && remain <= URGENT_MS;
    $('timerWrap').classList.toggle('is-low', ratio <= 0.334 && remain > 0);
    $('timerWrap').classList.toggle('is-final', urgent);
    $('screen-quiz').classList.toggle('is-urgent', urgent);
    const num = $('timerNum');
    const sec = remain > 0 ? Math.max(1, Math.ceil(remain / 1000)) : 0;
    num.textContent = String(sec);
    num.classList.toggle('is-urgent', urgent);
  }

  function onUrgentEnter() {
    // 마지막 1초 진입: 짧은 틱 사운드 + 진동(지원 기기)
    sfx.urgent();
    vibrate(40);
  }

  function timerFrame(now) {
    if (state.phase !== 'answering') return;
    const remain = state.deadline - now;
    if (remain <= 0) {
      state.rafId = 0;
      paintTimer(0);
      onTimeout();
      return;
    }
    if (!state.urgent && remain <= URGENT_MS) {
      state.urgent = true;
      onUrgentEnter();
    }
    paintTimer(remain);
    const sec = Math.ceil(remain / 1000);
    if (sec !== state.lastTickSec) {
      state.lastTickSec = sec;
      if (sec > 1) sfx.tick();   // 마지막 1초는 긴박 틱이 대신한다
    }
    state.rafId = requestAnimationFrame(timerFrame);
  }

  /* ───────────── 응답 처리 ───────────── */
  function onPick(displayIdx) {
    if (state.phase !== 'answering') return;
    const now = performance.now();
    const elapsed = Math.min(TIME_LIMIT_MS, Math.max(0, now - state.qShownAt));
    clearRaf();

    const isCorrect = displayIdx === state.displayAnswer;
    state.tapTimes.push(elapsed);
    state.results.push({ correct: isCorrect, ms: Math.round(elapsed) });
    if (isCorrect) state.correct++;

    reveal(displayIdx, isCorrect ? 'correct' : 'wrong');
  }

  function onTimeout() {
    if (state.phase !== 'answering') return;
    clearRaf();
    state.results.push({ correct: false, ms: null });
    reveal(null, 'timeout');
  }

  function reveal(picked, kind) {
    state.phase = 'revealing';

    const screen = $('screen-quiz');
    const btns = Array.from($('choices').querySelectorAll('.choice'));
    btns.forEach((b) => { b.disabled = true; });

    // 타이머 멈춤 + 긴박 연출 해제
    if (kind !== 'timeout') {
      paintTimer(Math.max(0, state.deadline - performance.now()));
    }
    $('timerNum').classList.remove('is-urgent');
    $('timerNum').classList.add('is-frozen');
    $('timerWrap').classList.remove('is-low', 'is-final');
    screen.classList.remove('is-urgent');
    state.urgent = false;

    const v = $('verdict');

    if (kind === 'correct') {
      // 정답: 기존처럼 정답 보기가 초록으로 0.8초 반짝
      btns.forEach((b, i) => {
        if (i === state.displayAnswer) b.classList.add('correct');
        else b.classList.add('is-dim');
      });
      v.textContent = '정답!';
      v.className = 'verdict show correct';
      sfx.correct(); vibrate(18);
      later(nextQuestion, REVEAL_MS);
      return;
    }

    // 오답·시간초과: 붉은 플래시(0.26초) + 짧은 비프음 → 정답 0.8초 표시 → 다음 문제
    btns.forEach((b, i) => {
      if (picked !== null && i === picked) b.classList.add('wrong');
      else b.classList.add('is-dim');
    });
    v.textContent = kind === 'wrong' ? '오답' : '시간 초과';
    v.className = `verdict show ${kind}`;

    screen.classList.remove('flash-bad');
    void screen.offsetWidth; // 애니메이션 재시작
    screen.classList.add('flash-bad');

    if (kind === 'wrong') { sfx.wrong(); vibrate([12, 30, 12]); }
    else { sfx.timeout(); vibrate([20, 40, 20]); }

    later(() => {
      screen.classList.remove('flash-bad');
      // 플래시 뒤에는 정답 보기를 초록으로 0.8초 반짝 표시
      Array.from($('choices').querySelectorAll('.choice')).forEach((b, i) => {
        b.classList.remove('is-dim');
        if (i === state.displayAnswer) b.classList.add('correct');
        else if (!(picked !== null && i === picked)) b.classList.add('is-dim');
      });
      later(nextQuestion, REVEAL_MS);
    }, BAD_FLASH_MS);
  }

  function nextQuestion() {
    if (state.phase !== 'revealing') return;
    state.index++;
    if (state.index >= state.count) { finishRun(); return; }
    showQuestion();
  }

  /* ───────────── 결과 계산 ───────────── */
  function finishRun() {
    clearRaf();
    state.phase = 'result';
    state.runEnd = performance.now();

    const count = state.count;
    const correct = state.correct;
    const rate = count ? Math.round((correct / count) * 100) : 0;
    const avgMs = state.tapTimes.length
      ? state.tapTimes.reduce((s, t) => s + t, 0) / state.tapTimes.length
      : null;
    // 실제 벽시계 시간에서 마지막 문제의 정답 반짝 시간은 제외
    const totalMs = Math.max(0, state.runEnd - state.runStart - REVEAL_MS);
    const topPercent = estimateTopPercent(rate, avgMs);

    state.run = {
      runId: 'r' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7),
      count, correct, rate, avgMs, totalMs, topPercent,
      registered: false, rank: null, entryRunId: null,
    };

    showScreen('result');
    window.scrollTo(0, 0);
    renderResult();
  }

  /** 예상 순위(상위 %): 정답률 중심 + 반응속도 소폭 보정 — 프로토타입 추정 곡선 */
  function estimateTopPercent(rate, avgMs) {
    const speedPenalty = avgMs == null ? 4 : Math.min(4, Math.max(0, (avgMs - 1100) / 1000) * 2);
    const score = Math.max(0, Math.min(100, rate - speedPenalty));
    const pts = [
      [100, 1], [95, 3], [90, 5], [85, 8], [80, 12], [70, 22],
      [60, 36], [50, 50], [40, 66], [30, 80], [20, 90], [0, 99],
    ];
    for (let i = 0; i < pts.length - 1; i++) {
      const [hi, p1] = pts[i];
      const [lo, p2] = pts[i + 1];
      if (score <= hi && score >= lo) {
        const t = (hi - score) / (hi - lo);
        return Math.max(1, Math.round(p1 + (p2 - p1) * t));
      }
    }
    return 50;
  }

  function scoreMessage(rate) {
    if (rate === 100) return '완벽! 3초의 지배자 🏆';
    if (rate >= 90) return '어마어마한 상식 실력! 🔥';
    if (rate >= 80) return '상식 고수 인정! 👍';
    if (rate >= 60) return '잘했어요, 한 끗 차이! ⚡';
    if (rate >= 40) return '절반은 넘겼어요. 한 판 더!';
    return '다음엔 더 잘할 수 있어요!';
  }

  function fmtSec(ms) {
    return (ms / 1000).toFixed(2) + '초';
  }
  function fmtDuration(ms) {
    const total = Math.max(0, Math.round(ms / 1000));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return m > 0 ? `${m}분 ${s}초` : `${s}초`;
  }

  /* ───────────── 결과 렌더 ───────────── */
  let numAnimId = 0;
  function animateNumber(node, from, to, dur) {
    cancelAnimationFrame(numAnimId);
    const t0 = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - t0) / dur);
      const eased = 1 - Math.pow(1 - p, 3);
      node.textContent = String(Math.round(from + (to - from) * eased));
      if (p < 1) numAnimId = requestAnimationFrame(step);
    };
    numAnimId = requestAnimationFrame(step);
  }

  function renderResult() {
    const r = state.run;
    if (!r) return;

    $('resSet').textContent = `${r.count}문제`;
    $('hallSet').textContent = `${r.count}문제`;
    $('resCorrect').textContent = `${r.correct} / ${r.count} 정답`;
    $('resAvg').textContent = r.avgMs == null ? '—' : fmtSec(r.avgMs);
    $('resTime').textContent = fmtDuration(r.totalMs);
    $('resRank').textContent = `상위 ${r.topPercent}%`;
    $('resMsg').textContent = scoreMessage(r.rate);

    // 정답률 링
    const ring = $('ringFg');
    const C = 2 * Math.PI * 52;
    ring.classList.remove('high', 'mid', 'low');
    ring.classList.add(r.rate >= 80 ? 'high' : r.rate >= 50 ? 'mid' : 'low');
    ring.style.transition = 'none';
    ring.style.strokeDashoffset = String(C);
    void ring.getBoundingClientRect();
    requestAnimationFrame(() => {
      ring.style.transition = '';
      ring.style.strokeDashoffset = String(C * (1 - r.rate / 100));
    });
    animateNumber($('resRate'), 0, r.rate, 650);

    // 명예의 전당 입력/메시지 초기화
    const input = $('nickInput');
    let savedNick = '';
    try { savedNick = localStorage.getItem(LS_NICK) || ''; } catch (_) { /* 무시 */ }
    input.value = savedNick;
    const msgEl = $('regMsg');
    msgEl.textContent = '';
    msgEl.classList.remove('is-warn');

    renderLeaderboard(null);
  }

  /* ───────────── 명예의 전당 (로컬) ───────────── */
  function clientId() {
    try {
      let id = localStorage.getItem(LS_CLIENT);
      if (!id) {
        id = 'c' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
        localStorage.setItem(LS_CLIENT, id);
      }
      return id;
    } catch (_) {
      return 'c-local';
    }
  }

  function isValidEntry(e) {
    return e && typeof e === 'object' && typeof e.nick === 'string' &&
      Number.isFinite(e.rate) && Number.isFinite(e.at);
  }

  function readBoards() {
    try {
      const raw = localStorage.getItem(LS_BOARD);
      const obj = raw ? JSON.parse(raw) : {};
      return obj && typeof obj === 'object' ? obj : {};
    } catch (_) { return {}; }
  }
  function writeBoards(boards) {
    try { localStorage.setItem(LS_BOARD, JSON.stringify(boards)); } catch (_) { /* 무시 */ }
  }
  function boardOf(count) {
    const boards = readBoards();
    const arr = boards[String(count)];
    return Array.isArray(arr) ? arr.filter(isValidEntry) : [];
  }
  function avgKey(e) {
    return e.avgMs == null || !Number.isFinite(e.avgMs) ? 99999 : e.avgMs;
  }
  function compareEntries(a, b) {
    if (b.rate !== a.rate) return b.rate - a.rate;
    if (avgKey(a) !== avgKey(b)) return avgKey(a) - avgKey(b);
    return (a.at || 0) - (b.at || 0);
  }
  function isBetter(a, b) {
    if (a.rate !== b.rate) return a.rate > b.rate;
    return avgKey(a) < avgKey(b);
  }

  function makeRow(rank, e, isMe) {
    const li = document.createElement('li');
    li.className = 'lb-row' + (isMe ? ' is-me' : '');

    const rk = document.createElement('span');
    rk.className = 'lb-rank';
    rk.textContent = String(rank);

    const nk = document.createElement('span');
    nk.className = 'lb-nick';
    nk.textContent = e.nick;

    const rt = document.createElement('span');
    rt.className = 'lb-rate';
    rt.textContent = `${e.rate}%`;

    const sp = document.createElement('span');
    sp.className = 'lb-spd';
    sp.textContent = e.avgMs == null || !Number.isFinite(e.avgMs) ? '—' : fmtSec(e.avgMs);

    li.append(rk, nk, rt, sp);
    return li;
  }

  function renderLeaderboard(highlightRunId) {
    const listEl = $('lbList');
    listEl.innerHTML = '';
    const list = boardOf(state.count).slice().sort(compareEntries);

    if (!list.length) {
      const li = document.createElement('li');
      li.className = 'lb-empty';
      li.textContent = '아직 기록이 없어요. 첫 번째 주인공이 되어 보세요!';
      listEl.appendChild(li);
      return;
    }

    const top = list.slice(0, 10);
    top.forEach((e, i) => {
      listEl.appendChild(makeRow(i + 1, e, !!highlightRunId && e.runId === highlightRunId));
    });

    if (highlightRunId) {
      const idx = list.findIndex((e) => e.runId === highlightRunId);
      if (idx >= 10) listEl.appendChild(makeRow(idx + 1, list[idx], true));
    }
  }

  function cleanNick(value) {
    return String(value || '')
      .replace(/[\u0000-\u001f\u007f]/g, '')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, MAX_NICK);
  }

  function onRegister() {
    const input = $('nickInput');
    const nick = cleanNick(input.value);
    if (!nick) {
      toast('닉네임을 입력해 주세요');
      input.focus();
      return;
    }
    input.value = nick;

    const r = state.run;
    if (!r) return;

    const entry = {
      id: clientId(),
      runId: r.runId,
      nick,
      rate: r.rate,
      correct: r.correct,
      total: r.count,
      avgMs: r.avgMs == null ? null : Math.round(r.avgMs),
      totalMs: Math.round(r.totalMs),
      at: Date.now(),
    };

    const boards = readBoards();
    const key = String(r.count);
    const list = Array.isArray(boards[key]) ? boards[key].filter(isValidEntry).slice() : [];
    const sameIdx = list.findIndex((e) => e.nick === nick);

    let targetRunId;
    let message;
    let warn = false;

    if (sameIdx >= 0) {
      if (isBetter(entry, list[sameIdx])) {
        entry.id = list[sameIdx].id || entry.id;
        list[sameIdx] = entry;
        targetRunId = entry.runId;
        message = `기록 갱신! '${nick}' 님 최고 기록이 올라갔어요.`;
      } else {
        targetRunId = list[sameIdx].runId;
        message = `'${nick}' 님은 기존 최고 기록이 더 높아 이번 기록은 남겨 뒀어요.`;
        warn = true;
      }
    } else {
      list.push(entry);
      targetRunId = entry.runId;
      message = `'${nick}' 님 기록이 등록됐어요!`;
    }

    list.sort(compareEntries);
    boards[key] = list.slice(0, 100);
    writeBoards(boards);
    try { localStorage.setItem(LS_NICK, nick); } catch (_) { /* 무시 */ }

    const rank = list.findIndex((e) => e.runId === targetRunId) + 1;
    r.registered = true;
    r.entryRunId = targetRunId;
    r.rank = rank;

    const msgEl = $('regMsg');
    msgEl.textContent = `${message} 명예의 전당 ${rank}위`;
    msgEl.classList.toggle('is-warn', warn);
    renderLeaderboard(targetRunId);
    toast(warn ? `기존 최고 기록 유지 · ${rank}위` : `명예의 전당 ${rank}위 등록!`);
  }

  /* ───────────── 결과 공유(클립보드) ───────────── */
  function buildShareText() {
    const r = state.run;
    if (!r) return '';
    const lines = [];
    lines.push(`⚡ 3초컷 · ${r.count}문제`);
    lines.push(`정답률 ${r.rate}% (${r.correct}/${r.count}) · 평균 반응속도 ${r.avgMs == null ? '—' : fmtSec(r.avgMs)}`);
    let third = `총 소요 ${fmtDuration(r.totalMs)} · 예상 순위 상위 ${r.topPercent}%`;
    if (r.registered && r.rank) third += ` · 명예의 전당 ${r.rank}위`;
    lines.push(third);
    lines.push(`👉 나도 도전하기: ${SHARE_URL}`);
    return lines.join('\n');
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_) { /* 폴백 */ }
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '0';
      ta.style.left = '0';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, text.length);
      const ok = document.execCommand('copy');
      ta.remove();
      return ok;
    } catch (_) {
      return false;
    }
  }

  async function onShare() {
    const text = buildShareText();
    const ok = await copyText(text);
    if (ok) {
      toast('결과가 클립보드에 복사됐어요! 붙여넣기로 공유하세요');
    } else {
      toast('복사가 안 됐어요. 아래 내용을 길게 눌러 복사해 주세요', 3200);
      try { window.prompt('결과를 복사해서 공유하세요', text); } catch (_) { /* 무시 */ }
    }
  }

  /* ───────────── 이벤트 연결 ───────────── */
  function goHome() {
    clearAllTimers();
    state.phase = 'idle';
    state.run = null;
    showScreen('home');
    window.scrollTo(0, 0);
  }

  function bindEvents() {
    // 첫 클릭/터치/키 입력에서 Web Audio 잠금 해제 (모바일 자동재생 정책 대응)
    const unlockAudio = () => {
      initAudio();
      window.removeEventListener('pointerdown', unlockAudio);
      window.removeEventListener('keydown', unlockAudio);
    };
    window.addEventListener('pointerdown', unlockAudio, { passive: true });
    window.addEventListener('keydown', unlockAudio);

    // 문제 수 선택 (첫 화면의 유일한 선택지)
    document.querySelectorAll('.count-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        if (state.phase !== 'idle') return;
        const count = Number(btn.dataset.count);
        if (![20, 50, 100].includes(count)) return;
        initAudio();
        if (!state.bank) {
          setBankStatus('문제를 불러오는 중…');
          try { await loadBankOnce(); }
          catch (_) {
            toast('문제를 불러오지 못했어요. 잠시 후 다시 눌러 주세요.');
            return;
          }
        }
        if (state.bank.questions.length < count) {
          toast('문제가 부족해요. 새로고침해 주세요.');
          return;
        }
        startRun(count);
      });
    });

    // 보기 선택: 터치/마우스는 pointerdown으로 즉시 반응, 키보드·보조기술은 click으로
    const choicesEl = $('choices');
    choicesEl.addEventListener('pointerdown', (e) => {
      if (state.phase !== 'answering') return;
      if (e.button !== undefined && e.button !== 0) return;
      const btn = e.target.closest('.choice');
      if (!btn || btn.disabled) return;
      e.preventDefault();
      onPick(Number(btn.dataset.idx));
    });
    choicesEl.addEventListener('click', (e) => {
      if (state.phase !== 'answering') return;
      const btn = e.target.closest('.choice');
      if (!btn || btn.disabled) return;
      onPick(Number(btn.dataset.idx));
    });

    // 키보드 1·2·3 / A·S·D
    window.addEventListener('keydown', (e) => {
      if (state.phase !== 'answering') return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const k = e.key.toLowerCase();
      let idx = -1;
      if (k === '1' || k === 'a') idx = 0;
      else if (k === '2' || k === 's') idx = 1;
      else if (k === '3' || k === 'd') idx = 2;
      if (idx >= 0) {
        e.preventDefault();
        onPick(idx);
      }
    });

    // 탭 전환 후 복귀 시 만료된 타이머 정리
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && state.phase === 'answering') {
        if (performance.now() >= state.deadline) {
          clearRaf();
          paintTimer(0);
          onTimeout();
        }
      }
    });

    // 결과 화면 버튼
    $('regBtn').addEventListener('click', onRegister);
    $('nickInput').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        onRegister();
        $('nickInput').blur();
      }
    });
    $('shareBtn').addEventListener('click', onShare);

    $('retryBtn').addEventListener('click', () => {
      if (!state.bank || !state.count) return;
      initAudio();
      startRun(state.count);
    });

    $('homeBtn').addEventListener('click', goHome);
  }

  /* ───────────── 시작 ───────────── */
  function init() {
    bindEvents();
    loadBankOnce()
      .then(() => {
        // 첫 화면이 그려진 직후 문제 은행을 미리 받아 둔다
      })
      .catch(() => { /* 상태 문구로 안내됨 */ });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
