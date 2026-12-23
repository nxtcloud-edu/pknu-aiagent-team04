// 내 에이전트 플랫폼의 화면 코드. dashboard.py의 JSON API를 부르는 클라이언트다.
// 새 기능은 먼저 dashboard.py에 API를 더하고, 여기서 그 API를 부른다.
// 화면은 엔진 이름을 따로 다루지 않는다. 엔진 목록은 /api/engines에서 받는다.
//
// 흐름: 처음에 /api/state로 지금 상태를 읽는다. 그 뒤로는 /api/events로 서버의 사건을 받아 화면에 옮긴다.

const $ = (id) => document.getElementById(id);

// 화면의 상태. 서버에서 받은 것을 한곳에 둔다.
const S = {
  engines: [],          // 엔진 목록(로그인 상태 포함)
  conversation: null,   // 지금 대화(메시지 포함)
  state: "idle",        // 서버가 열어 둔 엔진 세션의 상태
  engine: null,         // 그 세션의 엔진
  login: {},            // 엔진 이름 → 마지막 로그인 사건
};
let last = 0;           // 마지막으로 받은 사건 번호
let epoch = null;       // 서버를 켤 때마다 바뀌는 값. 바뀌면 처음부터 다시 읽는다
let answer = null;      // 지금 쓰는 중인 답 칸
let work = null;        // 이번 차례의 "작업 과정 보기" 칸. 답을 쓰는 동안만 있다
let waiting = [];       // 아직 차례가 시작되지 않아, 다음 차례의 칸에 넣을 것
let settlement = {};    // 마지막으로 받은 정산표. 예시 문장에 참여자 이름을 쓴다
const cards = {};       // 허락 카드: 번호 → 칸

// ---- 도구 ----

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(label, onclick, className) {
  const b = el("button", className || "", label);
  b.type = "button";
  b.onclick = onclick;
  return b;
}

const busy = () => S.state === "starting" || S.state === "busy";
const firstLine = (text) => (text || "").split("\n")[0].slice(0, 120);
const showError = (e) => add("note error", e.message);

// ---- 이름과 색 (custom/brand.json) ----

async function loadBrand() {
  const brand = await api("GET", "/api/brand");
  document.title = brand.name;
  $("brand-name").textContent = brand.name;
  $("brand-tagline").textContent = brand.tagline || "";
  if (brand.accent) document.documentElement.style.setProperty("--accent", brand.accent);
}

// ---- 엔진 세션의 상태 ----

const STATE = { idle: "대기 중", starting: "연결하는 중", ready: "준비됨", busy: "답을 쓰는 중", error: "오류" };

function setStatus(data) {
  const changed = data.state !== S.state || data.engine !== S.engine;
  S.state = data.state;
  S.engine = data.engine;
  const label = STATE[S.state] || S.state;
  $("status").textContent = S.engine ? `${S.engine} · ${label}` : label;
  $("status").dataset.state = S.state;
  $("send").disabled = busy();
  $("new-chat").disabled = busy();
  $("connect-hint").hidden = S.state !== "idle" && S.state !== "error";   // 연결되면 안내를 감춘다
  if (changed) renderEngines();
}

// ---- 설정 창 ----

function openSettings() {
  $("settings-error").textContent = "";
  $("settings").showModal();
}
$("open-settings").onclick = openSettings;
$("connect-hint-button").onclick = openSettings;
$("close-settings").onclick = () => $("settings").close();
$("settings").addEventListener("click", (event) => {   // 창 바깥의 어두운 곳을 누르면 닫는다
  if (event.target === $("settings")) $("settings").close();
});

// 설정 창이 대화를 가리므로, 엔진 버튼의 오류는 설정 창 안에 보인다.
const showEngineError = (e) => { $("settings-error").textContent = e.message; };
function engineApi(method, path, body) {
  $("settings-error").textContent = "";
  return api(method, path, body);
}

// ---- 엔진 카드(설정 창 안): 로그인 상태, 로그인, 연결 ----

async function loadEngines() {
  S.engines = (await api("GET", "/api/engines")).engines;
  renderEngines();
}

function loginBadge(e) {
  if (!e.installed) return ["설치 안 됨", "need"];
  if (e.loggedIn === true) return ["로그인됨", "ok"];
  if (e.loggedIn === false) return ["로그인 필요", "need"];
  return ["알 수 없음", ""];
}

function renderEngines() {
  const list = $("engine-list");
  list.innerHTML = "";
  if (!S.engines.length) list.append(el("p", "muted small", "엔진 목록을 읽는 중…"));
  const current = S.conversation && S.conversation.engine;
  for (const e of S.engines) {
    const card = el("div", "engine" + (e.name === current ? " current" : ""));
    const head = el("div", "engine-head");
    const [text, tone] = loginBadge(e);
    head.append(el("b", "", e.name), el("span", "badge " + tone, text));
    card.append(head);
    if (e.name === current) card.append(el("p", "muted small", "이 대화의 엔진"));
    if (!e.installed) card.append(installGuide(e.missing));

    const actions = el("div", "actions");
    const connected = e.name === S.engine && (S.state === "ready" || S.state === "busy");
    const connect = button(connected ? "연결됨" : "연결",
                           () => engineApi("POST", "/api/connect", { engine: e.name }).catch(showEngineError));
    connect.disabled = connected || busy() || !e.installed || e.loggedIn === false;
    actions.append(connect);
    if (e.installed && e.loginMode !== "terminal" && e.loggedIn !== true) {
      actions.append(button("로그인", () => engineApi("POST", `/api/login/${e.name}`).catch(showEngineError), "ghost"));
    } else if (e.installed && e.loginMode === "terminal" && e.loggedIn !== true) {
      actions.append(el("code", "", e.loginCommand));
    } else if (e.installed && e.canLogout && e.loggedIn === true) {
      actions.append(button("로그아웃", () => engineApi("POST", `/api/logout/${e.name}`).catch(showEngineError), "link"));
    }
    card.append(actions);
    if (S.login[e.name]) card.append(loginBox(e.name, S.login[e.name]));
    list.append(card);
  }
}

// 설치 안내: 이 PC에 없는 프로그램과 설치 방법 링크를 보여 준다.
function installGuide(missing) {
  const box = el("div", "small");
  box.append(el("p", "", "이 엔진을 쓰려면 아래 프로그램을 먼저 설치하세요."));
  for (const program of missing) {
    const line = el("p");
    line.append(el("b", "", program.name));
    if (program.url) {
      const link = el("a", "", "설치 방법 보기");
      link.href = program.url;
      link.target = "_blank";
      link.rel = "noopener";
      line.append(" ", link);
    }
    box.append(line);
  }
  box.append(el("p", "muted", "설치한 뒤 Git Bash를 새로 열고 총무 비서를 다시 켜세요."));
  return box;
}

// 로그인 상자: 주소(와 기기 코드)를 보여 주고, 코드 방식이면 받은 코드를 붙여 넣는다.
function loginBox(engine, event) {
  const box = el("div", "login-box");
  const cancel = () => button("취소", () => engineApi("DELETE", `/api/login/${engine}`).catch(showEngineError), "ghost");
  box.append(el("b", "", `${engine} 로그인`));
  switch (event.state) {
    case "started":
      box.append(el("div", "", "로그인 주소를 받는 중…"), cancel());
      break;
    case "waiting": {
      if (event.url) {
        const link = el("a", "", event.url);
        link.href = event.url;
        link.target = "_blank";
        box.append(el("div", "", "1. 이 주소를 열고 구독한 계정으로 로그인합니다."), link);
      }
      if (event.userCode) {
        box.append(el("div", "", "2. 주소의 화면에 이 코드를 넣습니다."), el("div", "code", event.userCode),
                   el("div", "muted small", "다 되면 이 상자가 저절로 바뀝니다."));
      }
      if (event.mode === "code") {
        box.append(el("div", "", "2. 로그인한 뒤 화면에 나온 코드를 복사해 붙여 넣습니다."));
        const input = el("input");
        input.placeholder = "코드 붙여 넣기";
        const row = el("div", "row");
        row.append(input, button("보내기", () => engineApi("POST", `/api/login/${engine}/code`, { code: input.value }).catch(showEngineError)));
        box.append(row);
      }
      box.append(cancel());
      break;
    }
    case "checking": box.append(el("div", "", "코드를 확인하는 중…")); break;
    case "done": box.append(el("div", "", "로그인했습니다. 이제 연결할 수 있습니다.")); break;
    case "logged_out": box.append(el("div", "", "로그아웃했습니다.")); break;
    case "cancelled": box.append(el("div", "", "로그인을 멈췄습니다.")); break;
    default: box.append(el("div", "", `로그인하지 못했습니다. ${event.message || ""}`));
  }
  return box;
}

// ---- 대화 기록 ----

function scrollDown() { $("log").scrollTop = $("log").scrollHeight; }

// 대화에 칸을 더한다. 예시 문장과 "일하는 중"은 늘 맨 아래에 둔다.
function put(node) {
  $("log").append(node);
  const last = $("log").querySelector(".placeholder") || work;
  if (last) $("log").append(last);
  scrollDown();
  return node;
}

function add(className, text) {
  if (className === "user") for (const p of $("log").querySelectorAll(".placeholder")) p.remove();
  return put(el("div", "msg " + className, text));
}

// 작업 과정: 쓴 도구, 바로 허락한 것, 플랫폼 안내, 사용량. 한 차례에 한 줄로 접어 둔다.
// 거절, 오류, 허락 카드, 알림은 총무가 알아야 하므로 접지 않는다.
function startWork() {
  work = el("details", "msg note");
  work.append(el("summary", "", "일하는 중… 작업 과정 보기"), ...waiting);
  waiting = [];
  put(work);
}

function addWork(node) {
  if (work) work.append(node);
  else waiting.push(node);
}

function endWork() {
  if (work) work.querySelector("summary").textContent = "작업 과정 보기";
  work = null;
}

// 대화를 처음부터 그린다.
function renderLog() {
  $("log").innerHTML = "";
  answer = work = null;
  waiting = [];
  for (const id of Object.keys(cards)) delete cards[id];
  for (const m of S.conversation.messages) renderMessage(m);
  renderExamples();
}

// 아직 아무 말도 하지 않은 대화에 예시 문장을 보인다. 누르면 입력칸에 넣기만 하고 보내지 않는다.
function renderExamples() {
  for (const p of $("log").querySelectorAll(".placeholder")) p.remove();
  if (!S.conversation || !settlement.state || $("log").querySelector(".msg.user")) return;
  const box = el("div", "placeholder");
  if (settlement.state === "no_meeting") {
    box.append(el("p", "", "먼저 \"모임 불러오기\"를 누르세요."));
  } else {
    const absent = otherMember(settlement);
    const examples = ["1차 치킨 45,000원, 2차 카페 10,000원 전원 참여로 정산해 줘"];
    if (absent) examples.push(`1차 치킨 45,000원 전원, 2차 카페 10,000원 ${absent} 제외하고 정산해 줘`);
    box.append(el("p", "", "쓴 돈을 이렇게 말해 보세요. 누르면 입력칸에 들어갑니다."),
               ...examples.map((text) => button(text, () => fillText(text), "ghost")));
    if (absent && settlement.state === "ready") {
      const paid = `${absent} 입금 완료`;
      box.append(el("p", "", "웹으로 보낸 뒤에는 입금 상태도 바꿀 수 있습니다."),
                 button(paid, () => fillText(paid), "ghost"));
    }
  }
  put(box);
}

// 예시와 안내에 쓸 이름. 총무가 아닌 첫 참여자이고, 없으면 undefined다.
function otherMember(data) {
  const s = data.settlement || data;
  const names = s.participants || (s.member_summary || []).map((m) => m.name);
  return names.find((name) => name !== s.organizer);
}

function fillText(text) {
  const box = $("text");
  box.value = box.value.trim() ? `${box.value.trimEnd()}\n${text}` : text;   // 쓰던 글은 지우지 않는다
  box.focus();
}

// 대화 기록의 메시지 하나(conversations.py의 꼴)를 그린다.
function renderMessage(m) {
  if (m.role === "user") return add("user", m.text);
  if (m.role === "preamble") return preambleNote(m);
  if (m.role === "note") return add(m.error ? "note error" : "note", m.text);
  if (m.role !== "agent") return;
  add("agent", m.text || "(답이 비어 있습니다)");
  for (const t of m.refused || []) add("note", "거절 · " + t);
  for (const t of m.notices || []) add("note", "플랫폼 · " + t);
  startWork();
  for (const t of m.tools || []) addWork(el("div", "", "도구 · " + t));
  finishTurn(m, m.engine);
}

// 한 차례의 끝. 제대로 끝나지 않았으면(한도, 멈춤, 오류) 까닭을 접지 않고 보인다.
function finishTurn(result, engine) {
  addWork(el("div", "", [result.stopLabel, `엔진 ${engine}`, result.usage].filter(Boolean).join(" · ")));
  if (result.stop !== "done") add("note", result.stopLabel);
  endWork();
}

// 플랫폼이 엔진에 보낸 안내. 눌러서 펼치면 실제로 간 글이 보인다.
function preambleNote(item) {
  const details = el("details");
  const carried = item.history ? ` · 앞의 대화 ${item.history}개를 넣음` : "";
  details.append(el("summary", "", `플랫폼이 보낸 안내 · 엔진 ${item.engine}${carried}`), el("pre", "", item.text));
  addWork(details);
}

function permissionCard(event) {
  const card = el("div", "card");
  const actions = el("div", "actions");
  actions.append(button("허락", () => api("POST", `/api/permissions/${event.id}`, { allow: true }).catch(showError)),
                 button("거절", () => api("POST", `/api/permissions/${event.id}`, { allow: false }).catch(showError), "ghost"));
  card.append(el("b", "", `허락 요청 · ${event.label}`), el("div", "detail", event.detail || ""), actions);
  put(card);
  cards[event.id] = card;
}

// ---- 정산표 ----

const won = (amount) => amount.toLocaleString("ko-KR") + "원";

async function loadSettlement() {
  settlement = await api("GET", "/api/settlement");
  renderSettlement(settlement);
  renderExamples();
}

function receiptRow(name, amount, className) {
  const row = el("div", "receipt-row" + (className ? " " + className : ""));
  row.append(el("span", "", name), el("span", "amount", amount));
  return row;
}

// 사람마다 낼 돈. 총무는 보내지 않으므로 흐리게 보인다.
function dueRows(settlement) {
  return settlement.member_summary.map((m) => {
    const organizer = m.name === settlement.organizer;
    return receiptRow(organizer ? `${m.name} (보내지 않음)` : m.name, won(m.total_due), organizer ? "muted" : "");
  });
}

// 금액은 서버가 계산한 것을 그대로 보인다. 화면에서 계산하지 않는다.
function renderSettlement(data) {
  const box = $("receipt");
  box.innerHTML = "";
  $("open-notice").hidden = $("open-sending").hidden = data.state !== "ready";
  const payer = data.state === "ready" && otherMember(data);
  $("paid-hint").hidden = !payer;
  $("paid-hint").textContent = payer ? `웹으로 보낸 뒤 돈을 받으면 채팅에 "${payer} 입금 완료"라고 말하세요.` : "";
  if (data.state === "no_meeting") {
    box.append(el("p", "receipt-note", "모임 정보가 없습니다. \"모임 불러오기\"를 누르세요."));
    return;
  }
  if (data.state === "no_expenses") {
    box.append(el("p", "receipt-meeting", data.title || ""), el("p", "receipt-note", `참여자 ${data.participants.join(", ")}`),
               el("p", "receipt-note", "쓴 돈을 채팅으로 말하면 여기에 정산표가 나옵니다."));
    return;
  }
  if (data.state === "error") {
    box.append(el("p", "receipt-note error", `계산하지 못했습니다. ${data.message}`));
    return;
  }
  const s = data.settlement;
  box.append(el("p", "receipt-meeting", s.title || ""),
             el("p", "receipt-note", [s.confirmed_time, s.confirmed_place].filter(Boolean).join(" · ")));
  const spent = el("div", "receipt-part");
  for (const e of s.expenses) {
    spent.append(receiptRow(e.item, won(e.total_amount)),
                 el("p", "receipt-note", `${e.targets.join(", ")} · ${e.targets.length}명 · 1인당 ${won(e.per_person_amount)}`));
  }
  const dues = el("div", "receipt-part");
  dues.append(el("h3", "", "낼 돈"), ...dueRows(s));
  const total = el("div", "receipt-part");
  total.append(receiptRow("낼 돈 합계", won(data.totals.charged)), receiptRow("총무가 받을 돈", won(data.totals.to_collect), "total"));
  box.append(spent, dues, total);
}

// ---- 모임 불러오기 ----

// 창 안의 세 칸 가운데 하나만 보인다: meeting-form(입력), meeting-confirm(바꿀지 묻기), meeting-result(불러온 모임)
function showMeetingPart(id) {
  for (const part of ["meeting-form", "meeting-confirm", "meeting-result"]) $(part).hidden = part !== id;
}

function openMeeting() {
  $("meeting-pin").value = "";
  $("meeting-error").textContent = "";
  showMeetingPart("meeting-form");
  $("meeting").showModal();
  $("meeting-code").focus();
}

async function loadMeeting(replace) {
  const buttons = [$("meeting-submit"), $("meeting-replace"), $("meeting-keep")];
  if (buttons[0].disabled) return;   // 불러오는 중에 또 누르면 넘긴다
  for (const b of buttons) b.disabled = true;
  $("meeting-submit").textContent = "불러오는 중…";
  $("meeting-error").textContent = "";
  try {
    const data = await api("POST", "/api/meeting",
                           { code: $("meeting-code").value.trim(), pin: $("meeting-pin").value.trim(), replace });
    if (!$("meeting").open && data.state === "confirm") return;   // 기다리는 사이에 창을 닫았다
    if (data.state === "confirm") askReplace(data);
    else showMeeting(data);
  } catch (e) {
    showMeetingPart("meeting-form");
    $("meeting-error").textContent = e.message;
    $("meeting-pin").value = "";
    $("meeting-pin").focus();
  } finally {
    for (const b of buttons) b.disabled = false;
    $("meeting-submit").textContent = "불러오기";
    if (!$("meeting-confirm").hidden) $("meeting-replace").focus();
  }
}

function askReplace(data) {
  const current = data.current ? `지금은 "${data.current}" 모임입니다. ` : "";
  const kept = data.expenses ? "적어 둔 지출은 지우지 않고 따로 보관하고, " : "";
  $("meeting-question").textContent = `${current}"${data.title}" 모임으로 바꿀까요? ${kept}대화를 새로 시작합니다.`;
  showMeetingPart("meeting-confirm");
}

function showMeeting(data) {
  const m = data.meeting;
  const box = $("meeting-result");
  $("meeting-pin").value = "";
  box.replaceChildren(el("h3", "", m.title), el("p", "", `${m.confirmed_time} · ${m.confirmed_place}`),
                      el("p", "", `참여자 ${m.participants.length}명: ${m.participants.join(", ")}`),
                      el("p", "", `총무: ${m.organizer}`));
  if (data.archived) box.append(el("p", "muted small", `앞 모임의 지출은 workspace/${data.archived}에 보관했습니다.`));
  box.append(el("p", "muted small", (data.changed ? "대화를 새로 시작했습니다. " : "") + "이제 쓴 돈을 채팅으로 말하세요."));
  showMeetingPart("meeting-result");
  box.focus();
  loadSettlement().catch(showError);
}

$("open-meeting").onclick = openMeeting;
$("meeting-form").onsubmit = (event) => { event.preventDefault(); loadMeeting(false); };
$("meeting-replace").onclick = () => loadMeeting(true);
$("meeting-keep").onclick = () => $("meeting").close();
$("close-meeting").onclick = () => $("meeting").close();
$("meeting").addEventListener("close", () => {   // PIN을 화면에 남기지 않는다. 닫힘 사건은 늦게 올 수 있어, 다시 연 창이면 넘긴다
  if (!$("meeting").open) $("meeting-pin").value = "";
});
$("meeting").addEventListener("click", (event) => {
  if (event.target === $("meeting")) $("meeting").close();
});

// ---- 정산을 웹으로 보내기 ----

let checked = null;   // 확인 카드에 보인 정산. 보낼 때 함께 보내, 그 사이에 바뀌었으면 서버가 멈춘다

// 지금 정산으로 확인 카드를 채운다. 보낼 정산이 없으면 카드를 숨기고 false를 돌려준다.
async function fillSending() {
  const data = await api("GET", "/api/settlement");
  renderSettlement(data);
  const ready = data.state === "ready";
  checked = ready ? data.settlement : null;
  $("sending-form").hidden = !ready;
  if (ready) {
    $("sending-card").replaceChildren(el("h3", "", checked.title || ""), ...dueRows(checked),
                                      receiptRow("총무가 받을 돈", won(data.totals.to_collect), "total"));
  }
  return ready;
}

async function openSending() {
  if (!$("sending-submit").disabled) {   // 보내는 중에 다시 열면 그대로 보인다
    $("sending-pin").value = "";
    $("sending-error").textContent = "";
    $("sending-result").hidden = true;
    if (!await fillSending()) return;
  }
  if (!$("sending").open) $("sending").showModal();
  $("sending-pin").focus();
}

async function sendSettlement() {
  if ($("sending-submit").disabled) return;   // 보내는 중에 또 누르면 넘긴다
  $("sending-submit").disabled = true;
  $("sending-submit").textContent = "보내는 중…";
  $("sending-error").textContent = "";
  try {
    const sent = await api("POST", "/api/settlement/send", { pin: $("sending-pin").value.trim(), settlement: checked });
    $("sending-form").hidden = true;
    $("sending-result").replaceChildren(el("h3", "", "웹으로 보냈습니다."),
      el("p", "", `참여자는 nice_meet 웹의 "${sent.title || "모임"}" 화면에 있는 "내 정산 보기"에서 낼 돈을 확인할 수 있습니다.`));
    $("sending-result").hidden = false;
    $("sending-result").focus();
    if (!$("sending").open) add("note", "플랫폼 · 정산을 nice_meet 웹으로 보냈습니다.");
  } catch (e) {
    $("sending-error").textContent = e.message;
    if (!$("sending").open) add("note error", `웹으로 보내지 못했습니다. ${e.message}`);
    await fillSending().catch(() => {});   // 정산이 바뀌었으면 새 금액을 보인다
  } finally {
    $("sending-pin").value = "";
    $("sending-submit").disabled = false;
    $("sending-submit").textContent = "보내기";
    if (!$("sending-form").hidden) $("sending-pin").focus();
  }
}

$("open-sending").onclick = () => openSending().catch(showError);
$("sending-form").onsubmit = (event) => { event.preventDefault(); sendSettlement(); };
$("close-sending").onclick = () => $("sending").close();
$("sending").addEventListener("close", () => {   // PIN을 화면에 남기지 않는다
  if (!$("sending").open) $("sending-pin").value = "";
});
$("sending").addEventListener("click", (event) => {
  if (event.target === $("sending")) $("sending").close();
});

// ---- 공지문 ----

// 누를 때마다 지금 정산표로 새로 만든다. 그사이 정산표가 바뀌었으면 화면의 정산표도 다시 읽는다.
async function openNotice() {
  const data = await api("POST", "/api/notice");
  await loadSettlement();
  if (data.state !== "ready") return;
  $("notice-text").value = data.text;
  $("notice-message").textContent = "";
  $("notice").showModal();
  // 미리보기 칸은 열 때마다 새로 만든다. 닫혔던 칸을 다시 쓰면 빈 화면이 나온다
  const frame = el("iframe");
  frame.title = "notice.html 미리보기";
  frame.setAttribute("sandbox", "");   // 스크립트를 막는다
  frame.srcdoc = data.html;
  $("notice-page").replaceChildren(frame);
}

async function copyNotice() {
  const box = $("notice-text");
  let copied = true;
  try {
    await navigator.clipboard.writeText(box.value);
  } catch (e) {   // 브라우저가 막으면 글을 선택해 예전 방식으로 복사한다
    box.select();
    copied = document.execCommand("copy");
  }
  $("notice-message").textContent = copied ? "복사했습니다. 채팅방에 붙여 넣으세요." : "복사하지 못했습니다. 글을 직접 선택해 복사해 주세요.";
}

$("open-notice").onclick = () => openNotice().catch(showError);
$("copy-notice").onclick = copyNotice;
$("close-notice").onclick = () => $("notice").close();
$("notice").addEventListener("click", (event) => {
  if (event.target === $("notice")) $("notice").close();
});

// ---- 입금 상태 확인 카드 ----

let checkedPayments = null;   // 카드에 보인 내용. 바꿀 때 함께 보내, 그 사이에 달라졌으면 서버가 멈춘다

async function loadPayments() {
  const data = await api("GET", "/api/payments");
  const ready = data.state === "ready";
  if (JSON.stringify(data) !== JSON.stringify(checkedPayments)) {   // 다른 내용이면 앞에서 넣던 것을 지운다
    $("payments-pin").value = "";
    $("payments-error").textContent = "";
  }
  checkedPayments = data;
  $("payments").hidden = data.state === "none";
  $("payments-title").textContent = ready ? `입금 상태를 바꿀까요? · ${data.title || "모임"}` : "입금 상태를 바꿀 수 없습니다";
  $("payments-list").replaceChildren(...(ready ? data.changes.map((c) => receiptRow(c.name, c.paid ? "입금 완료" : "미입금"))
                                               : [el("p", "", data.message || "")]));
  for (const id of ["payments-help", "payments-pin", "payments-submit"]) $(id).hidden = !ready;
  scrollDown();
}

async function askPayments(method, body) {
  const buttons = [$("payments-submit"), $("payments-cancel")];
  if (buttons[0].disabled) return;   // 보내는 중에 또 누르면 넘긴다
  for (const b of buttons) b.disabled = true;
  $("payments-error").textContent = "";
  let message = "";
  try {
    await api(method, "/api/payments", body);
  } catch (e) {
    message = e.message;
  }
  $("payments-pin").value = "";
  await loadPayments().catch(showError);   // 끝났으면 카드가 사라지고, 일부만 됐으면 남은 사람이 보인다
  $("payments-error").textContent = message;
  if (message && $("payments").hidden) add("note error", message);
  for (const b of buttons) b.disabled = false;
}

$("payments").onsubmit = (event) => {
  event.preventDefault();
  askPayments("POST", { pin: $("payments-pin").value.trim(), checked: checkedPayments });
};
$("payments-cancel").onclick = () => askPayments("DELETE");

// ---- 계좌번호 확인 카드 ----

let accountMeeting = null;   // 카드를 띄운 모임의 코드. 저장할 때 함께 보내, 그 사이에 모임이 바뀌었으면 서버가 멈춘다

function openAccount(data) {
  accountMeeting = data.meeting_code;
  $("account-title").textContent = `입금 계좌를 저장할까요? · ${data.title}`;
  $("account-value").value = data.account;
  $("account-pin").value = "";
  $("account-error").textContent = "";
  $("account").hidden = false;
  $(data.account ? "account-pin" : "account-value").focus();
  scrollDown();
}

function closeAccount() {   // 계좌번호와 PIN을 화면에도 남기지 않는다
  for (const id of ["account-value", "account-pin"]) $(id).value = "";
  $("account").hidden = true;
}

$("account").onsubmit = async (event) => {
  event.preventDefault();
  if ($("account-submit").disabled) return;   // 보내는 중에 또 누르면 넘긴다
  $("account-submit").disabled = $("account-cancel").disabled = true;
  $("account-error").textContent = "";
  try {
    await api("POST", "/api/account", { pin: $("account-pin").value.trim(), account: $("account-value").value, meeting_code: accountMeeting });
    closeAccount();
  } catch (e) {
    $("account-pin").value = "";
    $("account-error").textContent = e.message;
  }
  $("account-submit").disabled = $("account-cancel").disabled = false;
};
$("account-cancel").onclick = closeAccount;

// ---- 서버의 사건을 화면에 옮긴다 ----

// 답을 쓰는 중인 차례의 사건. 대화 기록에는 차례가 끝나야 남으므로 그동안은 사건으로 그린다.
const LIVE = ["text", "tool", "permission", "permission_result", "rule", "rule_error", "notice"];

function renderLive(event) {
  switch (event.type) {
    case "text":
      if (!answer) answer = add("agent", "");
      answer.textContent += event.text;
      scrollDown();
      return;
    case "tool": addWork(el("div", "", `도구 · ${event.label} · ${firstLine(event.detail)}`)); break;
    case "permission": permissionCard(event); break;
    case "permission_result": {
      const card = cards[event.id];
      if (card) card.querySelector(".actions").textContent = event.timeout ? "답이 없어 거절함" : event.allow ? "허락함" : "거절함";
      return;
    }
    case "rule": {
      const what = `${event.label} · ${firstLine(event.detail)}`;
      if (event.allow) addWork(el("div", "", `규칙(custom/rules.py) · 허락 · ${what}`));
      else add("note", `거절 · ${what}`);
      break;
    }
    case "rule_error": add("note error", event.message); break;
    case "notice": add("note", `플랫폼 · ${event.text}`); break;
  }
  answer = null;   // 도구나 알림 뒤에 오는 글은 새 칸에 쓴다
}

async function loadConversation(redraw) {
  S.conversation = await api("GET", "/api/conversation");
  if (redraw) renderLog();
  renderEngines();
}

function handle(event) {
  if (LIVE.includes(event.type)) return renderLive(event);
  switch (event.type) {
    case "user": endWork(); add("user", event.text); startWork(); answer = null; break;
    case "preamble": preambleNote(event); break;
    case "note": add("note", event.text); loadConversation(false).catch(showError); break;
    case "record_error": add("note error", event.message); break;
    case "done": finishTurn(event, S.engine); answer = null; loadSettlement().catch(showError); loadPayments().catch(showError); break;
    case "status":
      if (event.state === "error") endWork();
      if (event.state === "error" && event.message) {
        add("note error", `오류: ${event.message}`);
        loadSettlement().catch(showError);   // 멈추기 전에 지출을 고쳤을 수 있다
        loadPayments().catch(showError);
        $("settings-error").textContent = event.message;
      }
      setStatus(event);
      break;
    case "meeting": loadSettlement().catch(showError); loadPayments().catch(showError); break;   // 다른 탭에서 모임을 불러왔을 때도 바꾼다
    case "payments": loadPayments().catch(showError); break;
    case "conversation": loadConversation(true).catch(showError); break;
    case "login":
      S.login[event.engine] = event;
      if (["done", "logged_out", "failed", "cancelled"].includes(event.state)) loadEngines().catch(showError);
      else renderEngines();
      break;
  }
}

async function poll() {
  while (true) {
    try {
      const data = await api("GET", `/api/events?after=${last}`);
      if (data.epoch !== epoch) { await start(); continue; }   // 서버를 다시 켰다. 처음부터 다시 읽는다
      for (const event of data.events) handle(event);
      last = data.last;
      setStatus(data);
    } catch (e) {
      await new Promise((r) => setTimeout(r, 2000));
    }
  }
}

// ---- 보내기, 새 대화 ----

$("composer").onsubmit = async (event) => {
  event.preventDefault();
  const text = $("text").value.trim();
  if (!text || busy()) return;
  try {
    const reply = await api("POST", "/api/prompt", { text });
    if (reply.state === "account") openAccount(reply);   // 계좌번호가 든 말은 AI 대신 확인 카드로 온다
    $("text").value = "";
  } catch (e) { showError(e); }
};

$("text").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {   // 한글을 조합하는 중에는 보내지 않는다
    event.preventDefault();
    $("composer").requestSubmit();
  }
});

$("new-chat").onclick = () => api("POST", "/api/conversation/new").catch(showError);   // 화면은 사건을 받아 다시 그린다

// ---- 시작 ----

// 서버의 지금 상태를 읽는다. 답을 쓰는 중인 차례가 있으면 그 사건부터 이어 그린다.
async function start() {
  const state = await api("GET", "/api/state");
  last = state.last;
  epoch = state.epoch;
  S.conversation = state.conversation;
  renderLog();
  const said = state.conversation.messages.filter((m) => m.role !== "preamble").pop();
  if (["starting", "busy"].includes(state.state) && said && said.role === "user") {   // 답을 쓰는 중에 화면을 열었다
    startWork();
    for (const event of state.live) if (LIVE.includes(event.type)) renderLive(event);
  }
  setStatus(state);
  renderEngines();
  loadSettlement().catch(showError);
  loadPayments().catch(showError);
  loadEngines().catch(showError);   // 로그인 상태를 보는 데 시간이 걸려서 기다리지 않는다
}

loadBrand().catch(() => {});
start().catch(showError).finally(poll);
