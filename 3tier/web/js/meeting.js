// 모임 만들기와 닉네임 참여 화면. 주소가 #/meet/<코드>이면 참여 화면, 아니면 만들기 화면입니다.
import { createMeeting, getMeeting, joinMeeting } from "./api.js";
import { initSettlement, loadSettlement, resetSettlementState } from "./settlement.js";
import { initTimeVote, renderTimeVote, resetVoteState } from "./vote.js";

const $ = (id) => document.getElementById(id);

function show(viewId) {
  for (const id of ["view-create", "view-created", "view-join"]) {
    $(id).hidden = id !== viewId;
  }
}

function setError(id, message) {
  $(id).textContent = message || "";
}

function inviteLink(code) {
  return location.origin + location.pathname + "#/meet/" + code;
}

function myKey(code) {
  return "nice_meet:" + code;
}

// ---- 만들기 ----
$("create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setError("create-error", "");
  try {
    const r = await createMeeting($("title").value, $("organizer").value);
    localStorage.setItem(myKey(r.meeting_code), JSON.stringify({
      participant_id: r.participant_id,
      nickname: $("organizer").value.trim(),
      pin: r.pin,
    }));
    $("created-code").textContent = r.meeting_code;
    $("created-pin").textContent = r.pin;
    $("created-link").value = inviteLink(r.meeting_code);
    show("view-created");
  } catch (err) {
    setError("create-error", err.message);
  }
});

$("copy-link").addEventListener("click", () => {
  const input = $("created-link");
  input.select();
  // HTTP 주소에서는 navigator.clipboard가 막히므로 예전 방식을 씁니다.
  const ok = document.execCommand("copy");
  $("copy-msg").textContent = ok ? "복사했습니다." : "링크를 직접 선택해서 복사해 주세요.";
});

$("go-meeting").addEventListener("click", () => {
  location.hash = "#/meet/" + $("created-code").textContent;
});

// ---- 참여 ----
let currentCode = null;

function renderMeeting(m) {
  $("join-title").textContent = m.title;
  $("join-organizer").textContent = m.organizer;
  const list = $("participants");
  list.replaceChildren();
  for (const name of m.participants) {
    const li = document.createElement("li");
    li.textContent = name;
    if (name === m.organizer) {
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = "총무";
      li.append(" ", badge);
    }
    list.append(li);
  }
}

function renderMine(code) {
  const saved = localStorage.getItem(myKey(code));
  const mine = saved ? JSON.parse(saved) : null;
  $("join-form").hidden = mine !== null;
  $("me").hidden = mine === null;
  if (mine) $("me-name").textContent = mine.nickname;
  return mine;
}

async function openMeeting(code) {
  currentCode = code;
  setError("join-error", "");
  try {
    const meeting = await getMeeting(code);
    renderMeeting(meeting);
    const mine = renderMine(code);
    renderTimeVote(meeting, mine);
    await loadSettlement(meeting, mine);
    show("view-join");
  } catch (err) {
    show("view-create");
    setError("create-error", err.message);
  }
}

$("join-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setError("join-error", "");
  try {
    const nickname = $("nickname").value;
    const r = await joinMeeting(currentCode, nickname);
    localStorage.setItem(myKey(currentCode), JSON.stringify({
      participant_id: r.participant_id,
      nickname: r.nickname,
    }));
    $("nickname").value = "";
    await openMeeting(currentCode);
  } catch (err) {
    setError("join-error", err.message);
  }
});

// ---- 주소 보고 화면 고르기 ----
function route() {
  const match = location.hash.match(/^#\/meet\/([A-Za-z0-9]+)$/);
  if (match) {
    openMeeting(match[1]);
  } else {
    resetVoteState();
    resetSettlementState();
    show("view-create");
  }
}

initTimeVote(openMeeting);
initSettlement();
window.addEventListener("hashchange", route);
route();
