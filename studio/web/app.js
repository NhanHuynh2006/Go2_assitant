/* GoVoice Studio — giao dien (v0.4). Chi VE va gui lenh: moi tinh toan nang (ban do, A*, LLM, dieu khien) o backend
   hoac tren cho. Hai che do: Mo phong (Gazebo) va Cho that (agent tren cho qua SSH + HTTP). */
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const TOKEN = new URLSearchParams(location.search).get("token") || "";
const RCOL = ["#4d9fff", "#ff8a3d", "#4cc38a", "#c678dd"];
const OBJ_RGB = {
  "đen": "#2a2a2a", "trắng": "#f2f2f2", "xám": "#9aa0a6", "đỏ": "#e5484d", "nâu": "#a0622d",
  "cam": "#ff8b2b", "vàng": "#f2c94c", "xanh lá": "#46b864", "xanh dương": "#3d7be6",
  "tím": "#9b59d0", "hồng": "#ff7eb6", "xanh": "#3d9be6",
};
const SPEEDS = { 0: [0.3, 0.15, 0.5], 1: [0.6, 0.3, 1.0], 2: [0.8, 0.4, 1.2], 3: [1.0, 0.5, 1.5],
                 4: [1.5, 0.6, 2.0], 5: [2.0, 0.8, 2.5], 6: [2.5, 1.0, 3.0], 7: [3.7, 1.0, 4.0] };
const CTRL_SIM = [
  ["Trong bài báo", [["p3+geo-haz+gcv~t3~nl:ppl=32;ppl_len=0.5", "C1 · MPPI nhận biết rủi ro"],
                     ["p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5", "C1 + bộ nắn lệnh (cấu hình robot thực)"],
                     ["mppi~t3~nl:ppl=100;ppl_len=0.5", "B1 · MPPI chuẩn"],
                     ["dra~t3~nl:w_soft=300;w_hard=0;sig_w=1.2;sig0=0.05", "DRA* · DRA-MPPI"]]],
  ["Khác", [["mppi", "MPPI (như Nav2)"], ["dwa", "DWA"], ["rl", "RL (PPO)"], ["rl_safe", "RL + kiểm an toàn"], ["pp", "Bản cũ: dừng-quay-đi"]]],
];
const CTRL_DOG = [["Chạy trên robot", [["C1~cs", "C1 + nắn lệnh (đề xuất)"], ["C1", "C1"], ["B1~cs", "B1 + bộ nắn lệnh"], ["B1", "B1"]]]];
const QUICK_SIM = [["Tiến 1 m", "đi thẳng 1 mét", 1], ["Lùi 0,5 m", "lùi 0.5 mét", 1], ["Xoay trái", "xoay trái 90 độ", 1],
  ["Xoay phải", "xoay phải 90 độ", 1], ["Đứng dậy", "đứng lên", 1], ["Nằm xuống", "nằm xuống", 1], ["Chào", "chào đi", 1],
  ["Dừng", "dừng lại", 0], ["Vị trí hiện tại", "đang ở đâu", 0]];
const QUICK_DOG = [["Tiến 1 m", "đi thẳng 1 mét", 1], ["Lùi 0,5 m", "lùi 0.5 mét", 1], ["Xoay trái", "xoay trái 90 độ", 1],
  ["Xoay phải", "xoay phải 90 độ", 1], ["Dừng", "dừng lại", 0], ["Vị trí hiện tại", "đang ở đâu", 0]];

/* ------------------------------------------------------------------ tien ich */
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
async function api(path, body) {
  const opt = { method: body === undefined ? "GET" : "POST", headers: {} };
  if (TOKEN) opt.headers["x-token"] = TOKEN;
  if (body !== undefined) { opt.headers["content-type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  if (r.status === 204) return null;
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.headers.get("content-type")?.includes("json") ? r.json() : r;
}
function toast(msg, bad) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast on" + (bad ? " bad" : "");
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.className = "toast"), bad ? 4200 : 2800);
}
function fmtUp(s) { s = Math.round(s); return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} ph ${String(s % 60).padStart(2, "0")}` : `${Math.floor(s / 3600)} giờ ${Math.floor(s % 3600 / 60)} ph`; }
function setChip(sel, cls) { const c = $(sel); c.classList.remove("ok", "wait", "bad"); if (cls) c.classList.add(cls); }
function setStep(sel, cls, info) {
  const s = $(sel); s.classList.remove("ok", "wait", "bad"); if (cls) s.classList.add(cls);
  if (info !== undefined) { const sm = s.querySelector(".step-t small"); if (sm && sm.textContent !== info) { sm.textContent = info; sm.title = info; } }
}
function speedLabel(lv) { const v = SPEEDS[lv]; return `Mức ${lv} · ${String(v[0]).replace(".", ",")} m/s` + (lv == 7 ? " (tối đa)" : ""); }

/* hop thoai thay cho prompt()/confirm(): tra ve Promise */
function modal({ title, html = "", kind = "", input = null, select = null, ack = null, ok = "Đồng ý", okClass = "primary", cancel = "Huỷ" }) {
  return new Promise((resolve) => {
    $("#modalTitle").className = kind; $("#modalTitle").textContent = title;
    let body = html;
    if (input) body += `<input class="field" id="modalIn" placeholder="${esc(input.placeholder || "")}" value="${esc(input.value || "")}" maxlength="60">`;
    if (select) body += `<div class="list" id="modalList" style="max-height:280px">${select.length ? select.map((o, i) => `<div class="item" data-i="${i}"><span class="t">${esc(o.label)}</span><span class="faint" style="font-size:11px">${esc(o.sub || "")}</span></div>`).join("") : '<div class="empty">Chưa có mục nào.</div>'}</div>`;
    if (ack) body += `<label class="ack"><input type="checkbox" id="modalAck"><span>${esc(ack)}</span></label>`;
    $("#modalBody").innerHTML = body;
    $("#modalActions").innerHTML = (cancel ? `<button class="btn" data-a="0">${esc(cancel)}</button>` : "") + (ok ? `<button class="btn ${okClass}" data-a="1">${esc(ok)}</button>` : "");
    const bg = $("#modalBg"); bg.classList.remove("hidden");
    const okBtn = $("#modalActions [data-a='1']");
    const close = (v) => { bg.classList.add("hidden"); document.removeEventListener("keydown", onKey, true); resolve(v); };
    const val = () => (input ? $("#modalIn").value.trim() : true);
    if (ack && okBtn) { okBtn.disabled = true; $("#modalAck").addEventListener("change", (e) => (okBtn.disabled = !e.target.checked)); }
    $$("#modalActions button").forEach((b) => b.addEventListener("click", () => close(b.dataset.a === "1" ? val() : null)));
    if (select) $$("#modalList .item").forEach((it) => it.addEventListener("click", () => close(select[+it.dataset.i])));
    const onKey = (e) => {
      if (e.key === "Enter" && okBtn && !okBtn.disabled && !select) { e.preventDefault(); close(val()); }
      else if (e.key === "Escape") { close(null); }                    // Esc van E-STOP (xem phim tat)
    };
    document.addEventListener("keydown", onKey, true);
    setTimeout(() => (input ? $("#modalIn").focus() : (okBtn || $("#modalActions button"))?.focus()), 30);
  });
}

/* ------------------------------------------------------------------ trang thai */
const S = {
  st: null, mode: null, robots: [], people: [], scene: { places: [], objects: [] }, sel: null, target: "auto",
  layers: { grid: true, objects: true, places: true, paths: true, people: true, labels: true },
  picking: false, follow: false, mapImg: null, mapMeta: null, mapVer: -1,
  view: { cx: 0, cy: 0, k: 60 }, fitted: false, disp: {}, hist: {}, logs: [], logTab: "app",
  sceneLoaded: false, connected: false, lastMsgAt: 0, busyAll: false, motionOK: false, motionWhy: "",
  route: [], pop: null, aim: null, aimKind: null, markMode: false, originMode: false,
  dog: null, probeT: 0, dogBoot: null, autoConnBoot: null, jobPollUntil: 0, opened: {},
};

/* ------------------------------------------------------------------ websocket */
function connectWS() {
  const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws" + (TOKEN ? "?token=" + TOKEN : ""));
  ws.onopen = () => { S.connected = true; };
  ws.onclose = () => { S.connected = false; setChip("#chipLink", "bad"); $("#chipLinkTxt").textContent = "Mất backend"; setTimeout(connectWS, 1000); };
  ws.onmessage = (e) => {
    let st;
    try { st = JSON.parse(e.data.replace(/\bNaN\b|-?\bInfinity\b/g, "null")); } catch (err) { console.error(err); return; }
    onState(st);
  };
}

function applyMode(mode) {
  if (S.mode === mode) return;
  S.mode = mode;
  const dog = mode === "dog" || mode === "real";
  document.body.dataset.mode = mode;
  $$("#modeSeg button").forEach((b) => b.classList.toggle("on", b.dataset.m === (dog ? "dog" : "sim")));
  if (mode === "real") $("#modeSeg").classList.add("hidden");
  $("#simSetup").classList.toggle("hidden", dog);
  $("#dogSetup").classList.toggle("hidden", mode !== "dog");
  // bo nao + tro ly: buoc 2-3 cua mo phong, hoac nam trong buoc "Khoi dong tren cho"
  const slot = mode === "dog" ? $("#brainSlotDog") : $("#brainSlotSim");
  slot.appendChild($("#brainBlock"));
  $("#nLlm").textContent = mode === "dog" ? "·" : "2"; $("#nAsst").textContent = mode === "dog" ? "·" : "3";
  $("#chipBody").title = dog ? "Robot thực (agent trên robot)" : "Mô phỏng Gazebo";
  $$("#logTabs .dogonly").forEach((t) => t.classList.toggle("hidden", mode !== "dog"));
  $("#popObj").classList.toggle("hidden", mode !== "dog");
  fillCtrl(dog ? CTRL_DOG : CTRL_SIM);
  fillQuick(dog ? QUICK_DOG : QUICK_SIM);
  if (mode === "dog") {
    $("#splashTitle").textContent = "Chưa kết nối robot";
    $("#splashText").textContent = "Làm theo các bước ở cột trái: nhập IP, Kiểm tra, rồi Khởi động trên robot. Bản đồ và vị trí robot sẽ hiện ở đây.";
    $("#splashBtnTxt").textContent = "Kiểm tra kết nối";
    $("#splashNote").textContent = "Mỗi phiên: người vận hành cầm remote; tổ hợp L2+B là phanh khẩn cấp.";
    $("#legend").querySelector(".lgd.cam").parentElement.classList.add("hidden");
  } else if (mode === "real") {
    $("#splashNote").textContent = "Mô hình ngôn ngữ (LLM) → trợ lý trên robot thật.";
  }
  S.sceneLoaded = false; S.fitted = false; S.mapImg = null; S.mapVer = -1;
}

function onState(st) {
  S.st = st; S.lastMsgAt = performance.now(); S.dirty = true;
  applyMode(st.mode);
  const a = st.assistant, ready = a.ready;
  const dogMode = st.mode === "dog";

  // --- tro ly + LLM (ca 2 che do)
  const llm = st.procs.llm, llmOn = llm.healthy;
  setStep("#stLlm", llmOn ? "ok" : (llm.running ? "wait" : ""), llmOn ? (llm.args.model || "đang chạy") : llm.running ? "đang nạp model…" : (dogMode ? "tuỳ chọn · đang tắt" : "đang tắt"));
  $("#llmBtn").textContent = llm.running ? "Tắt" : "Bật";
  $("#llmBtn").classList.toggle("danger", llm.running);
  $("#llmBtn").disabled = !llm.running && llm.healthy;
  setChip("#chipLlm", llmOn ? "ok" : llm.running ? "wait" : "");
  const aCls = ready ? "ok" : (/đang|chưa thấy|chờ/.test(a.status) ? "wait" : (/lỗi|không/.test(a.status) ? "bad" : ""));
  setStep("#stAsst", aCls, a.status);
  $("#asstBtn").disabled = ready || /đang/.test(a.status);
  $("#asstBtn").textContent = ready ? "Đã kết nối" : "Kết nối";
  setChip("#chipAsst", ready ? "ok" : /đang|chờ/.test(a.status) ? "wait" : "");
  $("#cmd").disabled = !ready; $("#send").disabled = !ready; $("#mic").disabled = !ready;
  $("#cmd").placeholder = ready ? "Nhập lệnh, Enter để gửi" : "Kết nối trợ lý trước…";
  if (ready) {
    $("#mic").classList.toggle("on", !!a.voice);
    if (document.activeElement !== $("#tts")) $("#tts").checked = !!a.tts;
    if (document.activeElement !== $("#wake") && !$("#wake").dataset.dirty) $("#wake").value = (a.wake || []).join(", ");
  }
  if (a.controller && document.activeElement !== $("#ctrlSel")) {
    if (![...$("#ctrlSel").options].some((o) => o.value === a.controller)) {
      $("#ctrlSel").insertAdjacentHTML("beforeend", `<option value="${esc(a.controller)}">${esc(a.controller)}</option>`);
    }
    $("#ctrlSel").value = a.controller;
  }
  if (a.speed_level !== undefined && document.activeElement !== $("#speedSel")) { $("#speedSel").value = String(a.speed_level); speedInfo(a.speed_level); }

  if (dogMode) renderDog(st); else renderSim(st);

  // --- quyen chuyen dong (khoa nut khi chua san sang / lien ket cu)
  if (dogMode) {
    const d = st.dog || {};
    S.motionOK = ready && !!d.motion_ok;
    S.motionWhy = !ready ? "Trợ lý chưa kết nối" : (d.why_not || []).join("; ");
  } else {
    S.motionOK = ready && !(st.robots || []).every((r) => !r.pose);
    S.motionWhy = ready ? "" : "Kết nối trợ lý trước";
  }
  gateMotion();

  // --- robot
  const nowT = performance.now(); S.locT = S.locT || {}; S.locK = S.locK || {};
  for (const r of st.robots) {          // ke hoach MPPI doi 10 lan/s -> ve lai toi da 2 lan/s
    if (S.locK[r.key] && nowT - (S.locT[r.key] || 0) < 500 && r.local && r.local.length) r.local = S.locK[r.key];
    else { S.locK[r.key] = r.local; S.locT[r.key] = nowT; }
  }
  S.robots = st.robots; S.people = st.people;
  if (S.sel === null && S.robots.length) S.sel = S.robots[0].key;
  if (S.sel !== null && S.robots.length && !S.robots.some((r) => r.key === S.sel)) S.sel = S.robots[0].key;
  renderFleet(); renderTarget();
  if ((ready || dogMode) && !S.sceneLoaded) loadScene();

  // --- ban do
  if (st.map && st.map.ver !== S.mapVer && st.map.meta) {
    S.mapVer = st.map.ver; S.mapMeta = st.map.meta;
    const img = new Image();
    img.onload = () => { S.mapImg = img; S.dirty = true; if (!S.fitted && !S.scene.places.length && !S.robots.length) fitView(); };
    img.src = "/api/map.png?v=" + st.map.ver + (TOKEN ? "&token=" + TOKEN : "");
  }
  const mname = st.map && st.map.name;
  $("#mapNameChip").classList.toggle("hidden", !mname); $("#mapName").textContent = mname || "";
  $("#scanChip").classList.toggle("hidden", !(dogMode && st.scan && st.scan.on && st.map && st.map.meta));
  $("#scanChip").classList.toggle("ok", true);

  renderSys(st.sys || {});
  for (const l of st.feed) handleLine(l);
}

/* ------------------------------------------------------------------ mo phong */
function renderSim(st) {
  const sim = st.procs.sim, a = st.assistant, ready = a.ready;
  const simOn = sim.running || sim.external;
  setStep("#stSim", sim.running ? (ready ? "ok" : "wait") : sim.external ? "ok" : "",
    sim.running ? `${sim.args.robots} robot · ${sim.args.world === "voice_house" ? "Nhà nhỏ" : "Văn phòng"} · ${fmtUp(sim.uptime)}` : sim.external ? "đang chạy ngoài ứng dụng" : "đang tắt");
  $("#simBtn").textContent = simOn ? "Tắt" : "Bật";
  $("#simBtn").classList.toggle("danger", simOn);
  $("#simBtn").classList.toggle("primary", !simOn);
  for (const id of ["#simRobots", "#simGui", "#simWorld"]) $(id).disabled = simOn;
  $("#simRobots").title = simOn ? "Tắt mô phỏng trước để đổi số robot" : "Số robot";
  if (sim.running && sim.args.world && document.activeElement !== $("#simWorld")) $("#simWorld").value = sim.args.world;
  const nRun = sim.running ? +sim.args.robots : (sim.external && (st.robots || []).length ? (st.robots || []).length : 0);
  if (nRun && document.activeElement !== $("#simRobots")) $("#simRobots").value = String(Math.min(nRun, 2));
  setChip("#chipBody", simOn ? (ready ? "ok" : "wait") : "");
  $("#chipBodyTxt").textContent = "Mô phỏng";

  const mv = st.procs.movers || {};
  setStep("#stMovers", mv.running || mv.external ? "ok" : "",
    mv.running ? `${mv.args.n} người${mv.args.carts ? " + 3 xe" : ""} đang đi` : mv.external ? "đang chạy ngoài ứng dụng" : "không hoạt động");
  $("#moversBtn").textContent = mv.running || mv.external ? "Tắt" : "Bật";
  $("#moversBtn").classList.toggle("danger", !!(mv.running || mv.external));
  $("#moversBtn").disabled = !simOn;

  const wNow = st.procs.world, wA = a.world;
  const wBad = ready && wNow && wA && wNow !== wA;
  const nBad = ready && sim.running && sim.args.robots && (st.robots || []).length && (st.robots || []).length !== +sim.args.robots;
  $("#banner").classList.toggle("hidden", !(wBad || nBad));
  if (wBad) $("#bannerTxt").textContent = `Sim đang chạy “${wNow}”, trợ lý còn nạp “${wA}”.`;
  else if (nBad) $("#bannerTxt").textContent = `Sim đang có ${sim.args.robots} robot, trợ lý mới thấy ${(st.robots || []).length} robot.`;
  if (a.world && S.world !== a.world) { S.world = a.world; S.sceneLoaded = false; S.fitted = false; S.mapImg = null; }
  $("#splash").classList.toggle("hidden", ready || S.busyAll || simOn);
  $("#vitals").classList.add("hidden");
}

/* ------------------------------------------------------------------ cho that */
function openStep(n) {
  if (S.opened[n]) return;
  S.opened[n] = true;
  // mo buoc n, giu buoc ngay truoc (de xem ket qua), gap cac buoc khac lai
  $$("#dogSetup details.step").forEach((d) => { const i = +d.id.slice(5); d.open = i === n || (i === n - 1 && d.open); });
}
function renderDog(st) {
  const d = st.dog || {}; S.dog = d;
  const link = d.link || {}, ag = d.agent, job = d.job || {}, pr = d.probe;
  const a = st.assistant;
  $("#fakeTag").classList.toggle("hidden", !d.fake);
  if (document.activeElement !== $("#dogIp") && !$("#dogIp").dataset.dirty) $("#dogIp").value = d.ip || "";
  const recent = (d.recent || []).join("|");
  if ($("#dogIps").dataset.sig !== recent) { $("#dogIps").dataset.sig = recent; $("#dogIps").innerHTML = (d.recent || []).map((ip) => `<option value="${esc(ip)}">`).join(""); }

  // buoc 1: ket noi
  if (pr && pr.t !== S.probeT) { S.probeT = pr.t; renderProbe(pr, d); }
  setStep("#dStep1", pr ? (pr.ssh ? "ok" : "bad") : (link.up ? "ok" : ""),
    pr ? (pr.ssh ? `SSH tốt · ping ${pr.ping_ms ?? "—"} ms` : "không SSH được") : link.up ? "agent đang trả lời" : "chưa kiểm tra");

  // buoc 2: khoi dong
  const up = !!link.up;
  let s2 = "", c2 = "";
  if (job.running) { s2 = job.name + "…"; c2 = "wait"; }
  else if (up && ag) { s2 = `${ag.motion ? "chuyển động" : "chỉ đọc"} · mức ${ag.speed_level} · ${ag.controller}`; c2 = "ok"; }
  else if (job.code != null && job.code !== 0) { s2 = `${job.name}: lỗi (mã ${job.code})`; c2 = "bad"; }
  else if (link.has_token && !up) { s2 = "agent không trả lời"; c2 = pr && pr.agent ? "bad" : ""; }
  else s2 = "chưa chạy";
  setStep("#dStep2", c2, s2);
  $("#dogStart").disabled = !!job.running || up;
  if (up && ag && !S.radioTouched) {                  // tai lai trang: hien dung che do dang chay tren cho
    const want = ag.motion ? "motion" : "view";
    $$("#stackMode .radio").forEach((x) => x.classList.toggle("on", x.dataset.v === want));
  }
  $("#dogStart").title = up ? "Đang chạy: nhấn “Dừng phần mềm trên robot” trước nếu muốn đổi chế độ hoặc mức" : "";
  $("#dogStop").disabled = !!job.running || !(up || (pr && (pr.bridge || pr.agent)) || link.has_token);
  const wantJob = job.running || performance.now() < S.jobPollUntil;
  if (job.running) S.jobPollUntil = performance.now() + 4000;
  if (wantJob && (!S.jobPollT || performance.now() - S.jobPollT > 900)) {
    S.jobPollT = performance.now();
    api("/api/dog/logs?which=job").then((r) => { const v = $("#dogJob"); v.classList.toggle("hidden", !r.lines.length); v.textContent = r.lines.slice(-40).join("\n"); v.scrollTop = v.scrollHeight; }).catch(() => {});
  }
  // agent len -> tu noi tro ly (1 lan moi lan agent khoi dong)
  if (up && ag && !a.ready && !/đang/.test(a.status) && S.autoConnBoot !== ag.boot) {
    S.autoConnBoot = ag.boot;
    api("/api/assistant/connect", { tts: $("#tts").checked, wake: $("#wake").value }).catch(() => {});
  }
  if (up && ag && S.dogBoot !== ag.boot) { S.dogBoot = ag.boot; S.fitted = false; openStep(3); }

  // buoc 3: quet
  const scanning = !!(st.scan && st.scan.on);
  setStep("#dStep3", up ? (scanning ? "wait" : (st.map && st.map.name ? "ok" : "")) : "",
    !up ? "cần khởi động trước" : scanning ? "đang xây dựng bản đồ" : (st.map && st.map.name ? `đã mở “${st.map.name}”` : "đã dừng"));
  $("#scanToggle").innerHTML = `<svg class="i sm"><use href="#i-scan"/></svg>${scanning ? "Dừng xây dựng" : "Bắt đầu xây dựng"}`;
  $("#scanToggle").classList.toggle("primary", !scanning);
  // buoc 4: danh dau
  const np = S.scene.places.length, no = S.scene.objects.length;
  setStep("#dStep4", np + no ? "ok" : "", np + no ? `${np} địa điểm · ${no} đối tượng` : "chọn vị trí trên bản đồ để đặt tên");
  $("#originBtn").disabled = !up;
  // buoc 5: di toi
  setStep("#dStep5", d.motion_ok && a.ready ? "ok" : "", d.motion_ok && a.ready ? "sẵn sàng: chọn điểm đích để điều hướng" : ((d.why_not || [])[0] || (a.ready ? "" : "trợ lý chưa kết nối")));
  const why = $("#motionWhy");
  why.classList.toggle("hidden", !!(d.motion_ok && a.ready));
  why.className = "note " + (d.motion_ok && a.ready ? "ok" : "warn") + (d.motion_ok && a.ready ? " hidden" : "");
  why.textContent = "Nút đi đang khoá: " + ((d.why_not || []).concat(a.ready ? [] : ["trợ lý chưa kết nối"]).join("; ") || "—");

  // chip tren cung
  setChip("#chipBody", up ? (ag.motion ? "ok" : "wait") : (job.running ? "wait" : ""));
  $("#chipBodyTxt").textContent = up ? (ag.motion ? "Robot: chuyển động" : "Robot: chỉ đọc") : "Robot: tắt";
  const q = link.quality;
  setChip("#chipLink", q === "good" ? "ok" : q === "fair" ? "wait" : q === "bad" ? "bad" : (S.connected ? "" : "bad"));
  if (up) S.everUp = true;
  const lost = !up && S.everUp && link.has_token && !job.running;
  $("#chipLinkTxt").innerHTML = up ? `Liên kết <b>${link.rtt_ms} ms</b>` : lost ? "Mất liên kết" : "Liên kết: chưa có";
  if (lost) setChip("#chipLink", "bad");
  $("#lostChip").classList.toggle("hidden", !lost);
  if (lost) $("#lostTxt").textContent = `Mất liên kết ${link.age_s != null ? Math.round(link.age_s) + " s" : ""} · robot tự dừng sau 3 s`;
  $("#chipLink").title = up ? `Agent trên robot trả lời sau ${link.rtt_ms} ms; trạng thái mới cách đây ${link.age_s} s` : (link.err || "Chưa kết nối agent trên robot");

  // so do suc khoe trong the Robot
  const vit = $("#vitals"); vit.classList.remove("hidden");
  const stt = (ag && ag.status) || (pr && pr.status) || {};
  const age = (v) => (v == null ? "—" : `${Math.round(v * 1000)} ms`);
  vit.innerHTML = [
    ["Pin", stt.battery_pct != null ? `${stt.battery_pct} %` : "—"],
    ["Nhiệt động cơ", stt.motor_temp_max != null ? `${stt.motor_temp_max} °C` : "—"],
    ["Odom", ag ? age(ag.odom_age) : "—"], ["LiDAR", ag ? age(ag.lidar_age) : "—"],
    ["Bridge chặn", stt.blocked ? esc(stt.blocked) : "không"],
  ].map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
  if (ag && ag.note) vit.innerHTML += `<dt>Dừng vì</dt><dd title="${esc(ag.note)}">${esc(ag.note)}</dd>`;

  $("#splash").classList.toggle("hidden", up || !!S.everUp);   // dut tam thoi: giu ban do, bao bang chip do
}

function renderProbe(pr, d) {
  const kv = $("#probeKv"), pl = $("#probeProcs"), notes = $("#probeNotes");
  kv.classList.remove("hidden");
  const st = pr.status || {};
  kv.innerHTML = [
    ["Máy", pr.host || "—"], ["Ping", pr.ping_ms != null ? `${pr.ping_ms} ms` : "không trả lời"],
    ["SSH", pr.ssh ? "được" : "không"], ["Nhiệt Orin", pr.temp_c != null ? `${pr.temp_c} °C` : "—"],
    ["Pin", st.battery_pct != null ? `${st.battery_pct} %` : "— (bridge chưa chạy)"], ["Đĩa trống", pr.disk != null ? `${pr.disk} GB` : "—"],
    ["Gói phần mềm", pr.bundle ? "có" : "thiếu"], ["dog_agent.py", pr.agentfile ? "có" : "thiếu"],
  ].map(([k, v]) => `<dt>${k}</dt><dd title="${esc(v)}">${esc(v)}</dd>`).join("");
  pl.classList.toggle("hidden", !pr.procs.length);
  pl.innerHTML = pr.procs.map((p) => `<li title="${esc(p)}">${esc(p)}</li>`).join("");
  const n = [];
  if (!pr.ssh) n.push(`<div class="note bad">${esc(pr.msg || "Không SSH được")}. Kiểm tra: cùng Wi-Fi “NhanHuynh” hoặc cắm dây LAN; khoá ~/.ssh/go2_key.</div>`);
  if (pr.dup_bridge) n.push('<div class="note bad">Có 2 bridge cùng chạy: nhấn “Dừng phần mềm trên robot” rồi khởi động lại.</div>');
  if (pr.ssh && (!pr.bundle || !pr.agentfile)) n.push('<div class="note warn">Trên robot chưa có bản mới (thiếu dog_agent.py).</div><button class="btn sm" id="deployBtn"><svg class="i sm"><use href="#i-upload"/></svg>Triển khai phần mềm lên robot</button>');
  if (d.wifi_powersave) n.push(`<div class="note warn">Wi-Fi laptop (${esc(d.wifi_powersave)}) đang tiết kiệm điện: chuyển động của robot sẽ không liên tục. Tắt bằng: sudo iw dev ${esc(d.wifi_powersave)} set power_save off</div>`);
  if (pr.ssh && pr.bundle && pr.agentfile && !pr.dup_bridge) n.push('<div class="note ok">Sẵn sàng. Sang bước 2 để khởi động.</div>');
  notes.innerHTML = n.join("");
  $("#deployBtn")?.addEventListener("click", deploy);
  if (pr.ssh && pr.bundle && pr.agentfile) openStep(2);
}

async function probe() {
  const ip = $("#dogIp").value.trim();
  if (!ip) { toast("Nhập IP của robot trước", true); $("#dogIp").focus(); return; }
  $("#dogProbe").disabled = true; $("#dogProbe").textContent = "Đang kiểm…";
  try {
    if (ip !== (S.dog || {}).ip) { const c = await api("/api/dog/config", { ip }); if (!c.ok) { toast(c.msg, true); return; } }
    delete $("#dogIp").dataset.dirty;
    const r = await api("/api/dog/probe", {});
    toast(r.ok ? `Nối được ${ip}` : (r.msg || "Không SSH được"), !r.ok);
  } catch (e) { toast("Kiểm tra lỗi: " + e.message, true); }
  finally { $("#dogProbe").disabled = false; $("#dogProbe").textContent = "Kiểm tra"; }
}
async function deploy() {
  const ok = await modal({ title: "Triển khai phần mềm lên robot?", html: "<p>Đóng gói (kiểm hash mã đóng băng) bằng <code>deploy/make_bundle.sh</code>, chép lên robot và giải nén vào <code>~/govoice_real</code>. Không chạy gì trên robot.</p>", ok: "Chép" });
  if (!ok) return;
  const r = await api("/api/dog/deploy", {}); toast(r.msg, !r.ok); S.jobPollUntil = performance.now() + 60000;
}
async function ensureAck() {
  if (S.dog && S.dog.ack) return true;
  const ok = await modal({
    title: "Xác nhận an toàn", kind: "warn",
    html: `<ul><li>Robot được đặt tại khu vực thông thoáng, không có trẻ em hoặc vật dễ vỡ ở gần.</li><li>Bridge kẹp tốc độ theo mức, dừng sau 0,5 s không có lệnh.</li>
      <li>Mất liên kết 3 s thì agent trên robot tự dừng.</li><li>Khi cần gạt trên remote được tác động, robot ưu tiên lệnh từ remote.</li></ul>`,
    ack: "Tôi đang cầm remote, L2+B là phanh", ok: "Xác nhận", okClass: "primary",
  });
  if (!ok) return false;
  await api("/api/dog/ack", { ok: true });
  if (S.dog) S.dog.ack = true;
  return true;
}
async function dogStart() {
  const motion = $("#stackMode .radio.on").dataset.v === "motion";
  const lv = +$("#dogLevel").value;
  if (motion && !(await ensureAck())) return;
  const r = await api("/api/dog/start", { mode: motion ? "motion" : "view", level: lv });
  toast(r.ok ? `${r.msg}: khoảng 30 giây…` : r.msg, !r.ok);
  S.jobPollUntil = performance.now() + 60000; S.autoConnBoot = null;
}
async function dogStop() {
  const ok = await modal({ title: "Dừng phần mềm trên robot?", kind: "danger", html: "<p>Chạy <code>bash deploy/start_stack.sh stop</code>: dừng bridge, agent và mọi tiến trình script đã bật (theo PID). Robot không hoạt động, remote vẫn dùng được.</p>", ok: "Tắt", okClass: "danger" });
  if (!ok) return;
  const r = await api("/api/dog/stop", {}); toast(r.msg, !r.ok); S.jobPollUntil = performance.now() + 30000;
}

/* ------------------------------------------------------------------ khoa nut chuyen dong */
function gateMotion() {
  const ok = S.motionOK, why = S.motionWhy || "";
  for (const id of ["#routeGo", "#routeLoop", "#pickGoal"]) { $(id).disabled = !ok; $(id).title = ok ? $(id).dataset.t || $(id).title : why; }
  $$("#quick button").forEach((b) => { b.disabled = !(S.st && S.st.assistant.ready) || (b.dataset.m === "1" && !ok); });
  if (S.pop) { $("#popWhy").classList.toggle("hidden", ok); $("#popWhy").textContent = ok ? "" : why; if (!ok) $("#popGo").disabled = true; }
  $$(".list .item").forEach((it) => { it.classList.toggle("disabled", !ok); it.title = ok ? `Đi tới ${it.dataset.name}` : why; });
}

/* ------------------------------------------------------------------ robot */
function robotColor(r) { return RCOL[r.i % RCOL.length]; }
function stateBadge(state, busy) {
  if (/mất liên kết/.test(state)) return ["bad", "mất liên kết"];
  if (/phanh|nhường|kẹt|lùi/.test(state)) return ["warn", "đang tránh"];
  if (busy || /đi|xoay|vòng/.test(state)) return ["go", "đang chạy"];
  return ["", "chờ lệnh"];
}
function renderFleet() {
  const el = $("#fleet");
  $("#fleetCount").textContent = S.robots.length ? `${S.robots.length} robot` : "chưa có";
  if (!S.robots.length) {
    if (!el.querySelector(".empty")) el.innerHTML = `<div class="empty">${S.mode === "dog" ? "Khởi động trên robot để thấy vị trí." : "Chưa có robot: nhấn “Khởi động toàn bộ”."}</div>`;
    el.dataset.keys = "";
    return;
  }
  const keys = S.robots.map((r) => r.key).join("|");
  if (el.dataset.keys !== keys) {
    el.dataset.keys = keys;
    el.innerHTML = S.robots.map((r) => `
      <div class="robot" data-key="${esc(r.key)}" style="--c:${robotColor(r)}">
        <div class="robot-h"><b>${esc(r.label)}</b><span class="badge"></span></div>
        <div class="robot-state"></div>
        <div class="metrics"><div><span>x</span><b class="vx">—</b></div><div><span>y</span><b class="vy">—</b></div><div><span>hướng</span><b class="vh">—</b></div></div>
        <div class="radar" title="Khoảng trống phía trước"><i></i></div>
      </div>`).join("");
    el.querySelectorAll(".robot").forEach((c) => c.addEventListener("click", () => {
      S.sel = c.dataset.key; if (S.robots.length > 1) S.target = c.dataset.key; renderFleet(); renderTarget();
    }));
  }
  for (const r of S.robots) {
    const c = el.querySelector(`.robot[data-key="${CSS.escape(r.key)}"]`);
    if (!c) continue;
    c.classList.toggle("sel", r.key === S.sel);
    const [cls, txt] = stateBadge(r.state || "", r.busy);
    const b = c.querySelector(".badge"); b.className = "badge " + cls; b.textContent = txt;
    const rs = c.querySelector(".robot-state"); rs.textContent = r.state || ""; rs.title = r.state || "";
    if (r.pose) {
      c.querySelector(".vx").textContent = r.pose[0].toFixed(2);
      c.querySelector(".vy").textContent = r.pose[1].toFixed(2);
      c.querySelector(".vh").textContent = Math.round(r.pose[2] * 180 / Math.PI) + "°";
    }
    const f = r.free == null ? 0 : Math.max(0, Math.min(1, r.free / 3));
    const bar = c.querySelector(".radar i");
    bar.style.width = (f * 100).toFixed(0) + "%";
    bar.style.background = r.free == null ? "var(--text-3)" : r.free < 0.4 ? "var(--danger)" : r.free < 1 ? "var(--warn)" : "var(--ok)";
    c.querySelector(".radar").title = r.free == null ? "" : `Trống phía trước: ${r.free.toFixed(2)} m`;
  }
}
function renderTarget() {
  const seg = $("#target");
  if (S.robots.length <= 1) { seg.innerHTML = ""; seg.dataset.sig = ""; seg.classList.add("hidden"); $("#targetHint").textContent = ""; S.target = "auto"; return; }
  seg.classList.remove("hidden");
  const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const opts = [["auto", "Tự động"], ...S.robots.map((r) => [r.key, cap(r.label)]), ["all", "Tất cả"]];
  const sig = opts.map((o) => o[0]).join("|");
  if (seg.dataset.sig !== sig) {
    seg.dataset.sig = sig;
    seg.innerHTML = opts.map(([k, l]) => `<button data-k="${esc(k)}">${esc(l)}</button>`).join("");
    seg.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { S.target = b.dataset.k; renderTarget(); }));
  }
  seg.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.k === S.target));
  $("#targetHint").textContent = "gửi cho";
}
function prefix() {
  if (S.robots.length <= 1 || S.target === "auto") return "";
  if (S.target === "all") return S.robots.length === 2 ? "cả hai " : "tất cả ";
  const r = S.robots.find((x) => x.key === S.target);
  return r ? r.label + " " : "";
}

/* ------------------------------------------------------------------ danh sach */
async function loadScene() {
  S.sceneLoaded = true;
  try { S.scene = await api("/api/scene"); } catch (e) { S.sceneLoaded = false; return; }
  renderLists();
  if (!S.fitted) fitView();
  S.dirty = true;
}
function renderLists() {
  const q = $("#search").value.trim().toLowerCase();
  const pl = S.scene.places.filter((p) => !q || p.name.toLowerCase().includes(q));
  $("#placeList").innerHTML = pl.map((p) => `
    <div class="item" data-say="đi tới ${esc(p.name)}" data-name="${esc(p.name)}" data-x="${p.x}" data-y="${p.y}">
      <span class="pin"><svg class="i sm"><use href="#i-pin"/></svg></span><span class="t">${esc(p.name)}</span><span class="go">Đi tới</span></div>`).join("")
    || `<div class="empty">${S.mode === "dog" ? "Chưa có địa điểm: chọn vị trí trên bản đồ → Đặt tên." : "Không có địa điểm."}</div>`;
  const ob = S.scene.objects.filter((o) => !q || o.desc.toLowerCase().includes(q));
  $("#objList").innerHTML = ob.map((o) => `
    <div class="item" data-say="đi tới ${esc(o.desc)}" data-name="${esc(o.desc)}" data-x="${o.x}" data-y="${o.y}">
      <span class="sw" style="background:${OBJ_RGB[o.color] || "#888"}"></span><span class="t">${esc(o.desc)}</span><span class="go">Đi tới</span></div>`).join("")
    || `<div class="empty">${S.mode === "dog" ? "Chưa có đối tượng: chọn vị trí trên bản đồ → Đối tượng." : "Không có đối tượng."}</div>`;
  $$(".list .item").forEach((it) => {
    it.addEventListener("click", () => { if (!S.motionOK) return toast(S.motionWhy || "Chưa sẵn sàng", true); sendCmd(prefix() + it.dataset.say); });
    it.addEventListener("mouseenter", () => (S.hover = [+it.dataset.x, +it.dataset.y]));
    it.addEventListener("mouseleave", () => (S.hover = null));
  });
  gateMotion();
}

/* ------------------------------------------------------------------ chat */
function chatAdd(node) {
  const c = $("#chat");
  const stick = c.scrollHeight - c.scrollTop - c.clientHeight < 60;
  c.appendChild(node);
  while (c.children.length > 300) c.removeChild(c.children[1]);
  if (stick) c.scrollTop = c.scrollHeight;
}
function el(cls, text) { const d = document.createElement("div"); d.className = cls; d.textContent = text; return d; }
let lastBot = null;
function handleLine(l) {
  S.logs.push(l); if (S.logs.length > 1500) S.logs.shift();
  if (!$("#drawer").classList.contains("hidden") && S.logTab === "app") appendLog(l);
  const t = l.text.trim();
  if (l.src === "sys") { chatAdd(el("ev sys", t)); return; }
  let m;
  if ((m = t.match(/^(?:Bạn|Người dùng):\s*(.*)$/u))) { if (m[1]) chatAdd(el("msg me", m[1])); return; }
  if ((m = t.match(/^🗣️?\s*Nghe:\s*(.*)$/u))) { chatAdd(el("msg voice", m[1])); return; }
  if ((m = t.match(/^(?:🐶\s*Gô|🤖\s*Robot):\s*(.*?)\s*(?:\[([^\]]+)\])?$/u))) {
    const b = el("msg bot", m[1]);
    if (m[2]) { const meta = document.createElement("div"); meta.className = "meta"; const i = document.createElement("i"); i.textContent = m[2]; meta.appendChild(i); b.appendChild(meta); }
    chatAdd(b); lastBot = b; return;
  }
  if ((m = t.match(/⏱️?\s*STT\s*(\d+).*?=\s*(\d+)ms/u))) {
    if (lastBot) {
      let meta = lastBot.querySelector(".meta");
      if (!meta) { meta = document.createElement("div"); meta.className = "meta"; lastBot.appendChild(meta); }
      const i = document.createElement("i"); i.textContent = `${m[2]} ms` + (+m[1] ? ` (nhận dạng ${m[1]} ms)` : ""); meta.appendChild(i);
    }
    return;
  }
  if (t.includes("✅")) { chatAdd(el("ev ok", t.replace(/^\[[^\]]+\]\s*✅\s*/, "✓ ").replace(/✅\s*/, "✓ "))); return; }
  if (t.includes("🛑")) { chatAdd(el("ev bad", t.replace(/^\[[^\]]+\]\s*/, ""))); return; }
  if (t.includes("📢")) { chatAdd(el("ev", t.replace(/^📢\s*/, ""))); return; }
  if (t.includes("🧹")) { chatAdd(el("ev warn", t.includes("bỏ:") ? "Đã chặn: " + t.replace(/^.*?bỏ:\s*/, "") : t.replace(/^🧹\s*/, ""))); return; }
  if (/^(📍|💾|📂|📌|📦|🦺)/u.test(t)) { chatAdd(el("ev ok", t.replace(/^\S+\s*/u, ""))); return; }
  if (t.includes("🔇")) { chatAdd(el("ev sys", t.replace(/^🔇\s*/, ""))); return; }
  if (/^\[voice\]/.test(t)) { chatAdd(el("ev sys", t.replace(/^\[voice\]\s*/, "Mic: "))); return; }
  if (/Traceback|Error/.test(t) && !/throttled/.test(t)) chatAdd(el("ev bad", t.slice(0, 160)));
}
async function sendCmd(text) {
  text = (text || "").trim();
  if (!text) return;
  try {
    const r = await api("/api/say", { text });
    if (!r || !r.ok) toast("Trợ lý chưa sẵn sàng", true);
  } catch (e) { toast("Không gửi được lệnh", true); }
}

/* ------------------------------------------------------------------ tai nguyen laptop */
const SYS_KEYS = { cpu: ["cpu", "%"], ram: ["ram", "%"], gpu: ["gpu", "%"], vram: ["vram", "%"] };
function renderSys(s) {
  for (const m of $$(".meter")) {
    const k = m.dataset.k, [key, unit] = SYS_KEYS[k];
    const v = s[key];
    const h = (S.hist[k] = S.hist[k] || []);
    if (v != null && (!h.t || performance.now() - h.t > 900)) { h.push(v); h.t = performance.now(); if (h.length > 60) h.shift(); }
    const main = v == null ? "—" : Math.round(v) + unit; let tip = "";
    if (k === "cpu" && s.temp != null) tip = `${s.temp} °C`;
    if (k === "gpu" && s.gpu_temp != null) tip = `${s.gpu_temp} °C`;
    if (k === "ram" && s.ram_gb != null) tip = `${s.ram_gb} GB`;
    if (k === "vram" && s.vram_gb != null) tip = `${s.vram_gb} GB`;
    const b = m.querySelector("b");
    b.innerHTML = esc(main) + (tip ? `<span class="x"> · ${esc(tip)}</span>` : ""); m.title = `${m.dataset.t || k.toUpperCase()}: ${main}${tip ? " · " + tip : ""}`;
    const cv = m.querySelector("canvas"); if (cv.offsetParent) spark(cv, h, 100);
  }
}
function spark(cv, data, max) {
  const dpr = devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== w * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
  if (data.length < 2) return;
  const last = data[data.length - 1];
  const col = last > 85 ? "#f2534b" : last > 65 ? "#e0a42e" : "#4d9fff";
  const n = Math.max(data.length - 1, 1);
  g.beginPath();
  data.forEach((v, i) => { const x = (i / n) * w, y = h - 2 - (Math.min(v, max) / max) * (h - 4); i ? g.lineTo(x, y) : g.moveTo(x, y); });
  g.strokeStyle = col; g.lineWidth = 1.5; g.stroke();
  g.lineTo(w, h); g.lineTo(0, h); g.closePath();
  const grd = g.createLinearGradient(0, 0, 0, h); grd.addColorStop(0, col + "55"); grd.addColorStop(1, col + "00");
  g.fillStyle = grd; g.fill();
}

/* ------------------------------------------------------------------ ban do */
const cv = $("#map"), ctx = cv.getContext("2d");
function W2S(x, y) { const v = S.view; return [cv.clientWidth / 2 + (x - v.cx) * v.k, cv.clientHeight / 2 - (y - v.cy) * v.k]; }
function S2W(px, py) { const v = S.view; return [v.cx + (px - cv.clientWidth / 2) / v.k, v.cy - (py - cv.clientHeight / 2) / v.k]; }
function fitView() {
  const pts = [...S.scene.objects.map((o) => [o.x, o.y]), ...S.scene.places.map((p) => [p.x, p.y]),
    ...S.robots.filter((r) => r.pose).map((r) => r.pose)];
  if (S.mode === "dog") pts.push([0, 0]);
  if (pts.length < 2 && S.robots.some((r) => r.pose)) { const p = S.robots.find((r) => r.pose).pose; pts.push([p[0] - 4, p[1] - 3], [p[0] + 4, p[1] + 3]); }
  if (S.mapMeta && !pts.length) { const m = S.mapMeta; pts.push([m.x0, m.y0], [m.x0 + m.nx * m.res, m.y0 + m.ny * m.res]); }
  if (!pts.length || !cv.clientWidth) return;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of pts) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  const pad = 1.5;
  S.view.cx = (x0 + x1) / 2; S.view.cy = (y0 + y1) / 2;
  S.view.k = Math.max(12, Math.min(S.mode === "dog" ? 60 : 140, cv.clientWidth / (x1 - x0 + 2 * pad), (cv.clientHeight - 90) / (y1 - y0 + 2 * pad)));
  S.fitted = true; S.dirty = true;
}
function lerpAng(a, b, t) { let d = b - a; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; return a + d * t; }

/* ve THEO NHU CAU: khi co goi trang thai moi, khi keo/zoom, khi dang co hieu ung. Toi da 30 hinh/giay. */
let lastDraw = 0;
function needAnim() {
  if (S.hover || S.follow || S.aim) return true;
  for (const r of S.robots) {
    if (r.goal) return true;
    const d = S.disp[r.key];
    if (r.pose && d && (Math.abs(r.pose[0] - d[0]) > 0.003 || Math.abs(r.pose[1] - d[1]) > 0.003)) return true;
  }
  return false;
}
function tick(now) {
  requestAnimationFrame(tick);
  if (document.hidden) return;
  if (!S.dirty && !needAnim()) return;
  if (now - lastDraw < 33) return;
  lastDraw = now; S.dirty = false;
  draw();
}

/* nhan chu: gom lai, dat theo uu tien, BO nhan de len nhan khac (khong co chu chong chu) */
let LABELS = [];
function queueLabel(t, x, y, opt) { LABELS.push(Object.assign({ t, x, y, size: 11, prio: 0 }, opt)); }
function flushLabels() {
  const placed = [], W = cv.clientWidth, H = cv.clientHeight;
  LABELS.sort((a, b) => b.prio - a.prio);
  for (const L of LABELS) {
    ctx.font = `${L.bold ? 600 : 500} ${L.size}px Inter, "Segoe UI", system-ui, sans-serif`;
    const w = ctx.measureText(L.t).width + 12, h = L.size + 8;
    let x = L.x - w / 2, y = L.y - h / 2;
    if (x + w < 0 || x > W || y + h < 0 || y > H) continue;
    const hit = (bx, by) => placed.some((p) => bx < p[0] + p[2] + 2 && bx + w + 2 > p[0] && by < p[1] + p[3] + 2 && by + h + 2 > p[1]);
    if (hit(x, y)) {
      if (!L.force) continue;
      y -= h + 2; if (hit(x, y)) y += 2 * (h + 2);            // nhan robot: thu len tren / xuong duoi
    }
    placed.push([x, y, w, h]);
    ctx.fillStyle = L.bg ? L.bg + "eb" : "rgba(10,14,19,.8)";
    ctx.beginPath(); roundRect(ctx, x, y, w, h, 5); ctx.fill();
    ctx.fillStyle = L.bg ? "#04121f" : L.col || "#c9d4df"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(L.t, x + w / 2, y + h / 2 + 0.5);
  }
  LABELS = [];
}

function draw() {
  const dpr = devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const k = S.view.k, showLbl = S.layers.labels;
  LABELS = [];

  // luoi 1 m
  const [wx0, wy1] = S2W(0, 0), [wx1, wy0] = S2W(w, h);
  const step = k < 25 ? 2 : k < 120 ? 1 : 0.5;
  ctx.lineWidth = 1;
  for (let x = Math.floor(wx0 / step) * step; x <= wx1; x += step) {
    const [px] = W2S(x, 0); ctx.strokeStyle = Math.abs(x) < 1e-6 ? "#1f3347" : "#121c26";
    ctx.beginPath(); ctx.moveTo(Math.round(px) + .5, 0); ctx.lineTo(Math.round(px) + .5, h); ctx.stroke();
  }
  for (let y = Math.floor(wy0 / step) * step; y <= wy1; y += step) {
    const [, py] = W2S(0, y); ctx.strokeStyle = Math.abs(y) < 1e-6 ? "#1f3347" : "#121c26";
    ctx.beginPath(); ctx.moveTo(0, Math.round(py) + .5); ctx.lineTo(w, Math.round(py) + .5); ctx.stroke();
  }
  // ban do quet + song
  if (S.layers.grid && S.mapImg && S.mapMeta) {
    const m = S.mapMeta, [px, py] = W2S(m.x0, m.y0 + m.ny * m.res);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(S.mapImg, px, py, m.nx * m.res * k, m.ny * m.res * k);
  }
  // goc khung ban do (cho that): dat cho o day + huong mui ten khi mo ban do cu
  if (S.mode === "dog") {
    const [ox, oy] = W2S(0, 0);
    ctx.strokeStyle = "#e0a42e"; ctx.fillStyle = "#e0a42e"; ctx.lineWidth = 1.5;
    star(ox, oy, 7, 3); arrow(ox, oy, ox + Math.max(16, 0.5 * k), oy, "#e0a42e");
    if (showLbl) queueLabel("gốc", ox, oy + 16, { col: "#f2cd7e", size: 10.5, prio: 1 });
  }
  // do vat
  if (S.layers.objects) {
    for (const o of S.scene.objects) {
      const [px, py] = W2S(o.x, o.y);
      ctx.save(); ctx.translate(px, py); ctx.rotate(-o.yaw);
      const c = OBJ_RGB[o.color] || "#8892a0";
      ctx.fillStyle = c + "40"; ctx.strokeStyle = c + "cc"; ctx.lineWidth = 1.2;
      ctx.beginPath(); roundRect(ctx, -o.sx * k / 2, -o.sy * k / 2, Math.max(o.sx * k, 6), Math.max(o.sy * k, 6), 3); ctx.fill(); ctx.stroke();
      ctx.restore();
      if (showLbl && (k > 34 || S.mode === "dog")) queueLabel(o.desc, px, py, { size: 10.5, prio: 2 });
    }
  }
  // dia diem
  if (S.layers.places) {
    for (const p of S.scene.places) {
      const [px, py] = W2S(p.x, p.y);
      ctx.fillStyle = "#4d9fff"; ctx.beginPath();
      ctx.moveTo(px, py - 6); ctx.lineTo(px + 5, py); ctx.lineTo(px, py + 6); ctx.lineTo(px - 5, py); ctx.closePath(); ctx.fill();
      if (showLbl && (k > 12 || S.mode === "dog")) queueLabel(p.name, px, py - 14, { col: "#a9d3ff", size: 11, bold: true, prio: 3 });
    }
  }
  if (S.hover) {
    const [px, py] = W2S(S.hover[0], S.hover[1]); const r = 14 + 4 * Math.sin(performance.now() / 180);
    ctx.strokeStyle = "#4d9fffcc"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(px, py, r, 0, 7); ctx.stroke();
  }
  // quy dao + dich
  const now = performance.now();
  for (const r of S.robots) {
    const col = robotColor(r);
    if (S.layers.paths && r.path && r.path.length > 1) {
      ctx.setLineDash([7, 6]); ctx.lineDashOffset = -now / 40; ctx.strokeStyle = col; ctx.lineWidth = 2.2;
      ctx.beginPath(); r.path.forEach(([x, y], i) => { const [px, py] = W2S(x, y); i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); }); ctx.stroke();
      ctx.setLineDash([]);
    }
    if (S.layers.paths && r.local && r.local.length > 1) {
      ctx.strokeStyle = "#ffffffcc"; ctx.lineWidth = 3; ctx.lineCap = "round";
      ctx.beginPath(); r.local.forEach(([x, y], i) => { const [px, py] = W2S(x, y); i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); }); ctx.stroke();
      ctx.strokeStyle = col; ctx.lineWidth = 1.6; ctx.stroke(); ctx.lineCap = "butt";
    }
    if (r.goal) {
      const [gx, gy] = W2S(r.goal[0], r.goal[1]); const pr = 0.5 + 0.5 * Math.sin(now / 250);
      ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(gx, gy, 8 + 6 * pr, 0, 7); ctx.stroke();
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(gx, gy, 4, 0, 7); ctx.fill();
    }
  }
  // lo trinh dang chuan bi
  if (S.route.length) {
    ctx.strokeStyle = "#8b6cff"; ctx.lineWidth = 2; ctx.setLineDash([4, 4]);
    const sel = S.robots.find((r) => r.key === selNs());
    ctx.beginPath();
    if (sel && S.disp[sel.key]) { const [px, py] = W2S(S.disp[sel.key][0], S.disp[sel.key][1]); ctx.moveTo(px, py); }
    S.route.forEach(([x, y], i) => { const [px, py] = W2S(x, y); (i || sel) ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
    ctx.stroke(); ctx.setLineDash([]);
    S.route.forEach(([x, y], i) => {
      const [px, py] = W2S(x, y);
      ctx.fillStyle = "#8b6cff"; ctx.beginPath(); ctx.arc(px, py, 10, 0, 7); ctx.fill();
      ctx.fillStyle = "#fff"; ctx.font = "600 11px Inter, system-ui"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(String(i + 1), px, py + 0.5);
    });
  }
  if (S.pop) {
    const [px, py] = W2S(S.pop.x, S.pop.y);
    ctx.strokeStyle = "#4d9fff"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(px, py, 9, 0, 7); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(px - 15, py); ctx.lineTo(px - 5, py); ctx.moveTo(px + 5, py); ctx.lineTo(px + 15, py);
    ctx.moveTo(px, py - 15); ctx.lineTo(px, py - 5); ctx.moveTo(px, py + 5); ctx.lineTo(px, py + 15); ctx.stroke();
    ctx.fillStyle = "#4d9fff22"; ctx.beginPath(); ctx.arc(px, py, 0.22 * k, 0, 7); ctx.fill();
  }
  if (S.aim) {
    const col = S.aimKind === "origin" ? "#e0a42e" : "#4d9fff";
    const [px, py] = W2S(S.aim.x, S.aim.y), [qx, qy] = W2S(S.aim.ex, S.aim.ey);
    ctx.fillStyle = col; ctx.beginPath(); ctx.arc(px, py, 6, 0, 7); ctx.fill();
    if (Math.hypot(qx - px, qy - py) > 0.25 * k) arrow(px, py, qx, qy, col);
  }
  // nguoi
  if (S.layers.people) {
    for (const p of S.people) {
      const [px, py] = W2S(p.x, p.y);
      ctx.fillStyle = "#ff5a5233"; ctx.beginPath(); ctx.arc(px, py, 0.6 * k, 0, 7); ctx.fill();
      ctx.fillStyle = "#ff5a52"; ctx.beginPath(); ctx.arc(px, py, Math.max(4, 0.22 * k), 0, 7); ctx.fill();
      if (Math.hypot(p.vx, p.vy) > 0.05) { const [qx, qy] = W2S(p.x + p.vx * 1.2, p.y + p.vy * 1.2); arrow(px, py, qx, qy, "#ff8d86"); }
    }
  }
  // robot (noi suy giua cac goi 5 Hz)
  for (const r of S.robots) {
    if (!r.pose) continue;
    const d = (S.disp[r.key] = S.disp[r.key] || r.pose.slice());
    d[0] += (r.pose[0] - d[0]) * 0.25; d[1] += (r.pose[1] - d[1]) * 0.25; d[2] = lerpAng(d[2], r.pose[2], 0.25);
    const col = robotColor(r), [px, py] = W2S(d[0], d[1]);
    ctx.save(); ctx.translate(px, py); ctx.rotate(-d[2]);
    const L = Math.max(0.70 * k, 14), Wd = Math.max(0.31 * k, 7);
    if (r.key === S.sel) { ctx.strokeStyle = col + "66"; ctx.lineWidth = 6; ctx.beginPath(); roundRect(ctx, -L / 2 - 4, -Wd / 2 - 4, L + 8, Wd + 8, 7); ctx.stroke(); }
    ctx.fillStyle = col + "dd"; ctx.strokeStyle = "#0a0e13"; ctx.lineWidth = 1.5;
    ctx.beginPath(); roundRect(ctx, -L / 2, -Wd / 2, L, Wd, Math.min(6, Wd / 3)); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.moveTo(L / 2 + 2, 0); ctx.lineTo(L / 2 - Math.min(10, L / 4), -Wd / 3); ctx.lineTo(L / 2 - Math.min(10, L / 4), Wd / 3); ctx.closePath(); ctx.fill();
    ctx.restore();
    const busy = r.state && !/chờ lệnh/.test(r.state);
    queueLabel(r.label + (busy ? " · " + r.state : ""), px, py - Math.max(18, 0.45 * k), { size: 11.5, bold: true, bg: col, prio: 10, force: true });
  }
  flushLabels();
  placePop();
  if (S.follow) { const r = S.robots.find((x) => x.key === S.sel); if (r && S.disp[r.key]) { S.view.cx += (S.disp[r.key][0] - S.view.cx) * 0.1; S.view.cy += (S.disp[r.key][1] - S.view.cy) * 0.1; } }
  // thuoc ty le
  let m = 1;
  for (const c of [0.25, 0.5, 1, 2, 5, 10, 20]) { m = c; if (c * k >= 42) break; }
  $("#scaleBar").style.width = Math.round(m * k) + "px"; $("#scaleTxt").textContent = String(m).replace(".", ",") + " m";
}
setInterval(() => { if (S.connected && performance.now() - S.lastMsgAt > 3000) { setChip("#chipLink", "wait"); } }, 1000);
setInterval(() => { if (S.connected && S.mode !== "dog") { setChip("#chipLink", performance.now() - S.lastMsgAt < 3000 ? "ok" : "wait"); $("#chipLinkTxt").textContent = "Backend"; } }, 1000);
window.addEventListener("resize", () => { S.dirty = true; if (!S.userView) { clearTimeout(S._fitT); S._fitT = setTimeout(fitView, 150); } });
function roundRect(g, x, y, w, h, r) { g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }
function arrow(x0, y0, x1, y1, col) {
  ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
  const a = Math.atan2(y1 - y0, x1 - x0); ctx.beginPath(); ctx.moveTo(x1, y1);
  ctx.lineTo(x1 - 8 * Math.cos(a - 0.45), y1 - 8 * Math.sin(a - 0.45)); ctx.lineTo(x1 - 8 * Math.cos(a + 0.45), y1 - 8 * Math.sin(a + 0.45)); ctx.closePath(); ctx.fill();
}
function star(x, y, R, r) {
  ctx.beginPath();
  for (let i = 0; i < 10; i++) { const a = -Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? r : R; ctx.lineTo(x + rr * Math.cos(a), y + rr * Math.sin(a)); }
  ctx.closePath(); ctx.fill();
}

/* tuong tac ban do:
   bam 1 lan -> hop "Đi tới điểm này / Lộ trình / Đặt tên" (khong di nham khi bam lo); bam dup -> di luon
   Shift+bam -> them diem lo trinh; Cham nhanh (G): bam = di, bam-KEO = di + quay mat theo huong keo
   Can goc (cho that): bam cho cho dang dung, keo theo huong mui cho; keo nen = di chuyen; lan chuot = zoom */
let drag = null;
function evWorld(e) { const r = cv.getBoundingClientRect(); return S2W(e.clientX - r.left, e.clientY - r.top); }
function selNs() { return S.target !== "auto" && S.target !== "all" ? S.target : S.sel; }
cv.addEventListener("mousedown", (e) => {
  if (e.button !== 0) return;
  closeMenus();
  const [wx, wy] = evWorld(e);
  if (S.picking || S.originMode) { S.aim = { x: wx, y: wy, ex: wx, ey: wy }; S.aimKind = S.originMode ? "origin" : "goal"; S.dirty = true; return; }
  drag = { x: e.clientX, y: e.clientY, cx: S.view.cx, cy: S.view.cy, moved: false };
});
window.addEventListener("mouseup", (e) => {
  if (S.aim) {
    const a = S.aim, kind = S.aimKind; S.aim = null; S.dirty = true;
    const yaw = Math.hypot(a.ex - a.x, a.ey - a.y) > 0.25 ? Math.atan2(a.ey - a.y, a.ex - a.x) : null;
    if (kind === "origin") setOrigin(a.x, a.y, yaw ?? 0);
    else gotoPoint(a.x, a.y, yaw);
    return;
  }
  if (!drag) return;
  const d = drag; drag = null; cv.classList.remove("drag");
  if (d.moved || e.target !== cv) return;
  const [wx, wy] = evWorld(e);
  let best = null, bd = 0.45;
  for (const r of S.robots) if (r.pose) { const dd = Math.hypot(r.pose[0] - wx, r.pose[1] - wy); if (dd < bd) { bd = dd; best = r; } }
  if (best && !S.markMode) { S.sel = best.key; renderFleet(); hidePop(); return; }
  if (e.shiftKey && !S.markMode) { addRoute(wx, wy); return; }
  showPop(wx, wy);
  if (S.markMode) openNameForm("place");
});
cv.addEventListener("dblclick", (e) => { if (S.markMode || S.originMode) return; const [wx, wy] = evWorld(e); hidePop(); gotoPoint(wx, wy, null); });
window.addEventListener("mousemove", (e) => {
  const rect = cv.getBoundingClientRect();
  if (e.target === cv) { const [wx, wy] = S2W(e.clientX - rect.left, e.clientY - rect.top); $("#cursor").textContent = `x ${wx.toFixed(2)}, y ${wy.toFixed(2)}`; }
  if (S.aim) { const [wx, wy] = S2W(e.clientX - rect.left, e.clientY - rect.top); S.aim.ex = wx; S.aim.ey = wy; S.dirty = true; return; }
  if (!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (Math.abs(dx) + Math.abs(dy) > 3) { drag.moved = true; S.userView = true; cv.classList.add("drag"); S.follow = false; $("#follow").classList.remove("on"); }
  S.view.cx = drag.cx - dx / S.view.k; S.view.cy = drag.cy + dy / S.view.k; S.dirty = true;
});
cv.addEventListener("wheel", (e) => {
  e.preventDefault();
  const rect = cv.getBoundingClientRect(), mx = e.clientX - rect.left, my = e.clientY - rect.top;
  const [wx, wy] = S2W(mx, my);
  S.view.k = Math.max(8, Math.min(400, S.view.k * Math.exp(-e.deltaY * 0.0015))); S.userView = true;
  const [nx, ny] = S2W(mx, my); S.view.cx += wx - nx; S.view.cy += wy - ny; S.dirty = true;
}, { passive: false });

function hint(text) { const h = $("#maphint"); h.textContent = text || ""; h.classList.toggle("on", !!text); }
function setPicking(on) {
  if (on && !S.motionOK) { toast(S.motionWhy || "Chưa sẵn sàng", true); on = false; }
  S.picking = on; if (on) { setOrigin.cancel(); setMark(false); }
  $("#pickGoal").classList.toggle("on", on); cv.classList.toggle("picking", on || S.originMode);
  hint(on ? "Chọn đích nhanh: nhấn = đi tới · nhấn rồi kéo = chọn hướng quay mặt · G để tắt" : "");
  if (on) hidePop();
}
function setMark(on) {
  S.markMode = on; $("#markMode").classList.toggle("on", on);
  if (on) { if (S.picking) setPicking(false); setOrigin.cancel(); }
  hint(on ? "Gán nhãn: nhấn một điểm rồi nhập tên · Esc để thoát" : (S.picking || S.originMode ? $("#maphint").textContent : ""));
}
function startOrigin() {
  if (S.picking) setPicking(false); setMark(false);
  S.originMode = true; $("#originBtn").classList.add("on"); cv.classList.add("picking"); hidePop();
  hint("Căn gốc: nhấn vị trí hiện tại của robot rồi kéo theo hướng đầu robot · Esc để huỷ");
}
setOrigin.cancel = () => { if (!S.originMode) return; S.originMode = false; $("#originBtn").classList.remove("on"); cv.classList.toggle("picking", S.picking); hint(""); };
async function setOrigin(x, y, yaw) {
  setOrigin.cancel();
  const ok = await modal({ title: "Căn gốc bản đồ", kind: "warn",
    html: `<p>Robot đang đứng ở <b>x ${x.toFixed(2)}, y ${y.toFixed(2)}</b>, hướng đầu <b>${Math.round(yaw * 180 / Math.PI)}°</b>?</p><p>Agent trên robot đặt lại khung toạ độ cho khớp bản đồ đã lưu và xoá bản đồ sống (vẽ lại sau 1–2 s).</p>`, ok: "Căn gốc" });
  if (!ok) return;
  try { const r = await api("/api/dog/origin", { x, y, yaw }); toast(r.msg, !r.ok); } catch (e) { toast("Căn gốc lỗi: " + e.message, true); }
}

async function gotoPoint(x, y, yaw, name) {
  hidePop();
  if (!S.motionOK) return toast(S.motionWhy || "Chưa sẵn sàng", true);
  try {
    const r = await api("/api/goto_xy", { ns: selNs(), x, y, yaw, name });
    if (r && r.ok) toast(`Đi tới (${x.toFixed(1)}, ${y.toFixed(1)})` + (yaw != null ? `, quay ${Math.round(yaw * 180 / Math.PI)}°` : "")
      + (r.msg && r.msg.startsWith("Vùng này chưa") ? " · vùng chưa khảo sát: robot vừa di chuyển vừa xây dựng bản đồ" : ""));
    else toast(r ? r.msg : "Không gửi được", true);
  } catch (e) { toast("Không gửi được", true); }
}
const ST_TXT = { free: "trống", unknown: "chưa khảo sát", wall: "vật cản", outside: "ngoài bản đồ" };
async function showPop(x, y) {
  S.pop = { x, y }; S.dirty = true;
  $("#popXY").textContent = `x ${x.toFixed(2)}, y ${y.toFixed(2)}`;
  const st = $("#popState"); st.className = "st"; st.textContent = "…";
  $("#popNameRow").classList.add("hidden");
  $("#popGo").disabled = !S.motionOK; $("#popRoute").disabled = false;
  $("#popGo").innerHTML = '<svg class="i sm"><use href="#i-play"/></svg>Đi tới điểm này';
  $("#popWhy").classList.toggle("hidden", S.motionOK); $("#popWhy").textContent = S.motionOK ? "" : S.motionWhy;
  $("#pop").classList.remove("hidden"); placePop();
  try {
    const c = await api(`/api/check?x=${x}&y=${y}`);
    if (S.pop && S.pop.x === x) {
      st.className = "st " + c.state; st.textContent = ST_TXT[c.state] || c.state; st.title = c.msg;
      $("#popGo").disabled = !c.ok || !S.motionOK; $("#popRoute").disabled = !c.ok;
      if (!c.ok) $("#popGo").textContent = ({ wall: "Có vật cản", outside: "Ngoài bản đồ" }[c.state] || "Không đi được");
      $("#popGo").title = c.msg;
    }
  } catch (e) { /* backend kiem tra lai khi gui */ }
}
function hidePop() { if (!S.pop) return; S.pop = null; $("#pop").classList.add("hidden"); S.dirty = true; }
function placePop() {
  if (!S.pop) return;
  const [px, py] = W2S(S.pop.x, S.pop.y), p = $("#pop"), W = cv.clientWidth, H = cv.clientHeight, pw = p.offsetWidth || 236;
  let l = px + 16, t = py - 34;
  if (l + pw > W - 8) l = px - pw - 16;
  if (t + p.offsetHeight > H - 8) t = H - 8 - p.offsetHeight;
  if (t < 52) t = 52;
  p.style.left = Math.max(8, l) + "px"; p.style.top = t + "px";
}
function openNameForm(kind) {
  S.nameKind = kind;
  $("#popNameRow").classList.remove("hidden");
  $("#popColor").classList.toggle("hidden", kind !== "object");
  $("#popNameIn").placeholder = kind === "object" ? "ví dụ: ghế, tủ lạnh" : "ví dụ: góc đọc sách";
  $("#popNameIn").focus(); placePop();
}
$("#popGo").addEventListener("click", () => S.pop && gotoPoint(S.pop.x, S.pop.y, null));
$("#popRoute").addEventListener("click", () => { if (S.pop) { addRoute(S.pop.x, S.pop.y); hidePop(); } });
$("#popName").addEventListener("click", () => openNameForm("place"));
$("#popObj").addEventListener("click", () => openNameForm("object"));
$("#popNameOk").addEventListener("click", saveMark);
$("#popNameIn").addEventListener("keydown", (e) => { if (e.key === "Enter") saveMark(); });
$("#popColor").innerHTML = '<option value="">(không màu)</option>' + Object.keys(OBJ_RGB).filter((c) => c !== "xanh").map((c) => `<option>${c}</option>`).join("");
async function saveMark() {
  if (!S.pop) return;
  const name = $("#popNameIn").value.trim(); if (!name) return;
  const r = S.nameKind === "object"
    ? await api("/api/object", { label: name, color: $("#popColor").value, x: S.pop.x, y: S.pop.y })
    : await api("/api/place", { name, x: S.pop.x, y: S.pop.y });
  toast(r.ok ? `${r.msg}: nói “đi tới ${name}” để tới` : r.msg, !r.ok);
  if (r.ok) { $("#popNameIn").value = ""; hidePop(); S.sceneLoaded = false; loadScene(); }
}

function addRoute(x, y) { S.route.push([x, y]); renderRoute(); }
function renderRoute() {
  const n = S.route.length;
  $("#routebar").classList.toggle("hidden", !n);
  $("#routeN").textContent = `Lộ trình: ${n} điểm`; S.dirty = true;
}
async function sendRoute(loop) {
  if (!S.motionOK) return toast(S.motionWhy || "Chưa sẵn sàng", true);
  const r = await api("/api/route", { ns: selNs(), points: S.route, loop });
  toast(r.msg, !r.ok);
  if (r.ok) { S.route = []; renderRoute(); }
}
$("#routeGo").addEventListener("click", () => sendRoute(false));
$("#routeLoop").addEventListener("click", () => sendRoute(true));
$("#routeUndo").addEventListener("click", () => { S.route.pop(); renderRoute(); });
$("#routeClear").addEventListener("click", () => { S.route = []; renderRoute(); });

/* ban do: luu / mo / quet lai */
async function mapSave() {
  const name = await modal({ title: "Lưu bản đồ", html: `<p>Ghi <code>maps/&lt;tên&gt;.pgm/.yaml</code> (mở được bằng RViz/Nav2)${S.mode === "dog" ? ", kèm địa điểm và đối tượng đã gán nhãn" : ""}.</p>`,
    input: { placeholder: "tên bản đồ", value: (S.mode === "dog" ? "nha_" : "sim_") + new Date().toISOString().slice(0, 10) }, ok: "Lưu" });
  if (!name) return;
  const r = await api("/api/map/save", { name }); toast(r.msg, !r.ok);
}
async function mapOpen() {
  const r = await api("/api/maps");
  const pick = await modal({ title: "Mở bản đồ", html: S.mode === "dog" ? "<p>Sau khi mở: đặt robot ở gốc ★ (hoặc một vị trí đã biết) rồi nhấn <b>Căn gốc</b>.</p>" : "",
    select: r.maps.map((m) => ({ label: m.name, sub: new Date(m.t * 1000).toLocaleString("vi-VN", { hour12: false }), name: m.name })), ok: null });
  if (!pick) return;
  const rr = await api("/api/map/load", { name: pick.name }); toast(rr.msg, !rr.ok);
  S.sceneLoaded = false; loadScene();
}
async function mapClear() {
  const ok = await modal({ title: "Xây dựng lại bản đồ từ đầu?", kind: "danger", html: "<p>Xoá bản đồ đã xây dựng" + (S.mode === "dog" ? " (cả bản đồ sống trên robot). Địa điểm đã lưu kèm bản đồ cũ vẫn còn trong tệp của bản đồ đó." : ".") + "</p>", ok: "Xoá", okClass: "danger" });
  if (!ok) return;
  const r = await api("/api/map/clear", {}); toast(r.msg, !r.ok); S.sceneLoaded = false; loadScene();
}
function closeMenus() { $("#mapMenu").classList.add("hidden"); $("#layersMenu").classList.add("hidden"); }
$("#mapMenuBtn").addEventListener("click", (e) => {
  e.stopPropagation();
  const m = $("#mapMenu"), open = m.classList.contains("hidden");
  closeMenus(); if (!open) return;
  m.innerHTML = `<button data-a="save"><svg class="i sm"><use href="#i-save"/></svg><span class="t">Lưu bản đồ…</span></button>
    <button data-a="open"><svg class="i sm"><use href="#i-folder"/></svg><span class="t">Mở bản đồ…</span></button><hr>
    <button data-a="clear"><svg class="i sm"><use href="#i-trash"/></svg><span class="t">Quét lại từ đầu…</span></button>`;
  m.classList.remove("hidden");
  m.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { closeMenus(); ({ save: mapSave, open: mapOpen, clear: mapClear })[b.dataset.a](); }));
});
$("#layersBtn").addEventListener("click", (e) => { e.stopPropagation(); const m = $("#layersMenu"), open = m.classList.contains("hidden"); closeMenus(); if (open) m.classList.remove("hidden"); });
$("#layersMenu").addEventListener("click", (e) => e.stopPropagation());
$$("#layersMenu input").forEach((c) => c.addEventListener("change", () => { S.layers[c.dataset.layer] = c.checked; S.dirty = true; }));
document.addEventListener("click", (e) => { if (!e.target.closest(".dd")) closeMenus(); });

/* ------------------------------------------------------------------ dieu khien */
function fillQuick(list) {
  $("#quick").innerHTML = list.map(([l, c, m]) => `<button data-c="${esc(c)}" data-m="${m}" disabled title="“${esc(c)}”">${esc(l)}</button>`).join("");
  $$("#quick button").forEach((b) => b.addEventListener("click", () => sendCmd(prefix() + b.dataset.c)));
}
function fillCtrl(groups) {
  $("#ctrlSel").innerHTML = groups.map(([g, opts]) => `<optgroup label="${esc(g)}">${opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")}</optgroup>`).join("");
}
$("#ctrlSel").addEventListener("change", async () => {
  const sel = $("#ctrlSel"), name = sel.value, label = sel.selectedOptions[0]?.textContent || name;
  const r = await api("/api/controller", { name });
  toast(r && r.ok ? `Tránh vật cản: ${label}` : (r && r.msg) || "Studio đang chạy bản cũ: khởi động lại Studio", !(r && r.ok));
  sel.blur();
});
const lvOpts = Object.keys(SPEEDS).map((lv) => `<option value="${lv}">${speedLabel(lv)}</option>`).join("");
$("#speedSel").innerHTML = lvOpts; $("#dogLevel").innerHTML = lvOpts;
function speedInfo(lv, warn) {
  const v = SPEEDS[lv] || SPEEDS[0];
  const txt = `Tối đa: tiến ${v[0]} m/s · ngang ${v[1]} m/s · quay ${v[2]} rad/s`.replace(/(\d)\.(\d)/g, "$1,$2");
  $("#speedInfo").textContent = txt + (warn ? " — " + warn : "");
  if (document.activeElement !== $("#dogLevel")) $("#dogLevel").value = String(lv);
}
async function setSpeed(lv) {
  const r = await api("/api/speed", { level: lv });
  toast(r && r.ok ? r.msg : (r && r.msg) || "Studio đang chạy bản cũ: khởi động lại Studio", !(r && r.ok) || !!(r && r.need_restart));
  speedInfo(lv, r && r.need_restart ? (S.mode === "dog" ? "khởi động lại trên robot để dùng mức này" : "khởi động lại mô phỏng để mô hình Gazebo đạt vận tốc của mức này") : "");
  $("#speedSel").value = String(lv);
}
$("#speedSel").addEventListener("change", () => { setSpeed(+$("#speedSel").value); $("#speedSel").blur(); });
$("#dogLevel").addEventListener("change", () => setSpeed(+$("#dogLevel").value));
api("/api/speed").then((r) => { $("#speedSel").value = String(r.level); speedInfo(r.level); }).catch(() => speedInfo(0));

$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const v = $("#cmd").value.trim(); if (!v) return;
  const hasName = /^(con|cả|tất)\b/i.test(v);
  sendCmd((hasName ? "" : prefix()) + v); $("#cmd").value = "";
});
$("#estop").addEventListener("click", estop);
async function estop() {
  $("#estop").classList.add("hit"); setTimeout(() => $("#estop").classList.remove("hit"), 300);
  try {
    const r = await api("/api/estop", {});
    if (r && r.dog) toast(r.dog.agent ? "Đã dừng: lệnh tới agent trên robot + estop.sh qua SSH" : "Agent không trả lời: đã gửi estop.sh qua SSH. DÙNG REMOTE L2+B nếu robot còn chạy", !r.dog.agent);
    else toast(r && r.ok ? "Đã dừng khẩn cấp mọi robot" : "Trợ lý chưa kết nối", !(r && r.ok));
  } catch (e) { toast("E-STOP lỗi kết nối! Dùng remote L2+B", true); }
}
$("#mic").addEventListener("click", async () => {
  const on = !$("#mic").classList.contains("on");
  $("#mic").classList.toggle("on", on);
  await api("/api/voice", { on }); toast(on ? "Micro đang thu âm: có thể phát câu lệnh" : "Đã tắt mic");
});
$("#tts").addEventListener("change", () => api("/api/tts", { on: $("#tts").checked }));
$("#wake").addEventListener("input", () => ($("#wake").dataset.dirty = "1"));
$("#wake").addEventListener("change", async () => {
  delete $("#wake").dataset.dirty;
  await api("/api/wake", { wake: $("#wake").value }); toast($("#wake").value.trim() ? `Chỉ xử lý câu lệnh có “${$("#wake").value.trim()}”` : "Đã tắt từ đánh thức");
});

$("#simBtn").addEventListener("click", async () => {
  if (S.st && (S.st.procs.sim.running || S.st.procs.sim.external)) {
    if (!(await modal({ title: "Tắt mô phỏng?", kind: "danger", html: "<p>Robot sẽ dừng hoạt động. Trợ lý được nạp lại để lần bật sau nhận đúng số robot và mức tốc độ.</p>", ok: "Tắt", okClass: "danger" }))) return;
    const s = await api("/api/sim/stop", {});
    if (s && s.reload) toast("Đã tắt mô phỏng. Trợ lý đang nạp lại.");
    return;
  }
  const r = await api("/api/sim/start", { robots: +$("#simRobots").value, gui: $("#simGui").checked, world: $("#simWorld").value });
  if (r && r.msg) toast(r.msg, !r.ok);
  if (r && r.ok) {      // tu noi tro ly voi robot MOI khi sim da dung day
    toast(`Đang bật ${$("#simRobots").value} robot, mức ${$("#speedSel").value}… trợ lý sẽ tự kết nối sau khoảng 30 giây`);
    setTimeout(() => {
      if (!(S.st && S.st.assistant && S.st.assistant.ready))
        api("/api/assistant/connect", { tts: $("#tts").checked, wake: $("#wake").value }).catch(() => {});
    }, 15000);
  }
});
$("#llmBtn").addEventListener("click", async () => {
  if (S.st && S.st.procs.llm.running) { await api("/api/llm/stop", {}); return; }
  const r = await api("/api/llm/start", { model: $("#llmModel").value });
  if (r && r.msg) toast(r.msg, !r.ok);
});
$("#moversBtn").addEventListener("click", async () => {
  const m = S.st && S.st.procs.movers;
  if (m && (m.running || m.external)) { await api("/api/movers/stop", {}); return; }
  const r = await api("/api/movers/start", { n: +$("#moversN").value, carts: true }); toast(r.msg, !r.ok);
});
$("#bannerBtn").addEventListener("click", async () => {
  await api("/api/restart", {}); toast("Đang nạp lại trợ lý…");
  setTimeout(() => api("/api/assistant/connect", { tts: $("#tts").checked, wake: $("#wake").value }).catch(() => {}), 4000);
});
$("#asstBtn").addEventListener("click", () => api("/api/assistant/connect", { tts: $("#tts").checked, wake: $("#wake").value }));
async function runAll() {
  S.busyAll = true; $("#splash").classList.add("hidden");
  const st = S.st;
  try {
    if (st && st.mode === "sim" && !st.procs.sim.running && !st.procs.sim.external)
      await api("/api/sim/start", { robots: +$("#simRobots").value, gui: $("#simGui").checked, world: $("#simWorld").value });
    if (st && !st.procs.llm.running && !st.procs.llm.healthy) await api("/api/llm/start", { model: $("#llmModel").value });
    toast("Đang khởi động… robot đứng dậy sau khoảng 30 giây");
    await new Promise((r) => setTimeout(r, st && st.mode !== "sim" ? 1000 : 12000));
    await api("/api/assistant/connect", { tts: $("#tts").checked, wake: $("#wake").value });
  } catch (e) { toast("Khởi động lỗi: " + e.message, true); }
  setTimeout(() => (S.busyAll = false), 60000);
}
$("#runAll").addEventListener("click", runAll);
$("#splashRun").addEventListener("click", () => {
  if (S.mode === "dog") { $("#dStep1").open = true; $("#dogIp").focus(); probe(); }
  else runAll();
});

/* che do */
$$("#modeSeg button").forEach((b) => b.addEventListener("click", async () => {
  const m = b.dataset.m;
  if (!S.mode || m === S.mode) return;
  const toDog = m === "dog";
  const ok = await modal({ title: toDog ? "Chuyển sang chế độ robot thực?" : "Chuyển sang Mô phỏng?",
    html: toDog ? "<p>Backend nạp lại (khoảng 3 giây). Mô phỏng đang chạy (nếu có) vẫn giữ nguyên nhưng trợ lý sẽ điều khiển robot thực qua agent trên robot.</p>"
                : "<p>Backend nạp lại (khoảng 3 giây). Phần mềm đang chạy trên robot <b>vẫn chạy</b>: tắt nó ở bước 2 trước nếu không dùng nữa.</p>", ok: "Chuyển" });
  if (!ok) return;
  const r = await api("/api/mode", { mode: m });
  if (r.ok) { toast("Đang chuyển chế độ…"); setTimeout(() => location.reload(), 3500); } else toast(r.msg, true);
}));

/* cho that: nut */
$("#dogProbe").addEventListener("click", probe);
$("#dogIp").addEventListener("input", () => ($("#dogIp").dataset.dirty = "1"));
$("#dogIp").addEventListener("keydown", (e) => { if (e.key === "Enter") probe(); });
$$("#stackMode .radio").forEach((r) => r.addEventListener("click", () => {
  S.radioTouched = true;
  $$("#stackMode .radio").forEach((x) => x.classList.toggle("on", x === r));
  $("#dogStart").title = r.dataset.v === "motion" ? "Khởi động chế độ chuyển động (cần xác nhận an toàn)" : "Khởi động chế độ chỉ đọc";
}));
$("#dogStart").addEventListener("click", dogStart);
$("#dogStop").addEventListener("click", dogStop);
$("#scanToggle").addEventListener("click", async () => {
  const on = !(S.st && S.st.scan && S.st.scan.on);
  const r = await api("/api/scan", { on }); toast(r.msg, !r.ok);
});
$("#scanNew").addEventListener("click", mapClear);
$("#dogMapSave").addEventListener("click", mapSave);
$("#dogMapOpen").addEventListener("click", mapOpen);
$("#markMode").addEventListener("click", () => setMark(!S.markMode));
$("#originBtn").addEventListener("click", () => (S.originMode ? setOrigin.cancel() : startOrigin()));
$("#dogLogBtn").addEventListener("click", () => { $("#drawer").classList.remove("hidden"); showLog("job"); });

$("#pickGoal").addEventListener("click", () => setPicking(!S.picking));
$("#follow").addEventListener("click", () => { S.follow = !S.follow; $("#follow").classList.toggle("on", S.follow); });
$("#fit").addEventListener("click", () => { S.userView = false; fitView(); });
$$("#listTabs .tab").forEach((t) => t.addEventListener("click", () => {
  $$("#listTabs .tab").forEach((x) => x.classList.toggle("on", x === t));
  $("#placeList").classList.toggle("hidden", t.dataset.tab !== "places");
  $("#objList").classList.toggle("hidden", t.dataset.tab !== "objects");
}));
$("#search").addEventListener("input", renderLists);

/* nhat ky */
function appendLog(l) {
  const v = $("#logview"); const stick = v.scrollHeight - v.scrollTop - v.clientHeight < 40;
  v.textContent += (l.text || l) + "\n"; if (stick) v.scrollTop = v.scrollHeight;
}
async function showLog(tab) {
  S.logTab = tab;
  $$("#logTabs .tab").forEach((t) => t.classList.toggle("on", t.dataset.log === tab));
  const v = $("#logview");
  try {
    if (tab === "app") v.textContent = S.logs.map((l) => l.text).join("\n") + "\n";
    else if (["job", "agent", "bridge"].includes(tab)) { const r = await api("/api/dog/logs?which=" + tab); v.textContent = (r.lines || [r.msg]).join("\n") + "\n"; }
    else { const r = await api("/api/logs/" + tab); v.textContent = (r.lines || []).join("\n") + "\n"; }
  } catch (e) { v.textContent = "Không đọc được nhật ký: " + e.message; }
  v.scrollTop = v.scrollHeight;
}
$("#logsBtn").addEventListener("click", () => { $("#drawer").classList.remove("hidden"); showLog(S.logTab); });
$("#drawerClose").addEventListener("click", () => $("#drawer").classList.add("hidden"));
$$("#logTabs .tab").forEach((t) => t.addEventListener("click", () => showLog(t.dataset.log)));
setInterval(() => {
  if ($("#drawer").classList.contains("hidden") || S.logTab === "app") return;
  const remote = ["agent", "bridge"].includes(S.logTab);              // qua SSH: thua hon
  if (!remote || (Date.now() / 1000) % 6 < 2) showLog(S.logTab);
}, 2000);

/* phim tat */
window.addEventListener("keydown", (e) => {
  const typing = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
  if (e.key === "Escape") {          // AN TOAN TRUOC: Esc luon dung robot
    hidePop(); if (S.picking) setPicking(false); setMark(false); setOrigin.cancel(); closeMenus();
    estop(); e.preventDefault(); return;
  }
  if (typing || !$("#modalBg").classList.contains("hidden")) return;
  if (e.key === "/") { $("#cmd").focus(); e.preventDefault(); }
  else if (e.key === "m" || e.key === "M") { if (!$("#mic").disabled) $("#mic").click(); }
  else if (e.key === "g" || e.key === "G") setPicking(!S.picking);
  else if (e.key === "f" || e.key === "F") $("#follow").click();
});
setInterval(() => { $("#clock").textContent = new Date().toLocaleTimeString("vi-VN", { hour12: false }); }, 1000);

/* khoi dong */
(async function init() {
  try {
    const info = await api("/api/info");
    $("#llmModel").innerHTML = info.models.map((m) => `<option value="${esc(m.path)}">${esc(m.name.replace(/-q4_k_m\.gguf$|\.gguf$/, ""))}</option>`).join("")
      || '<option value="">(không có .gguf)</option>';
    applyMode(info.mode);
  } catch (e) { toast("Không kết kết nối được backend", true); applyMode("sim"); }
  connectWS();
  S.dirty = true;
  requestAnimationFrame(tick);
})();
