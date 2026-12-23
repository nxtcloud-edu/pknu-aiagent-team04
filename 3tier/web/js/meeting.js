// 모임 만들기와 닉네임 참여 화면. 주소가 #/meet/<코드>이면 참여 화면, 아니면 만들기 화면입니다.
import { initAdmin } from "./admin.js";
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
      participant_token: r.participant_token,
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

$("enter-form").addEventListener("submit", (e) => {
  e.preventDefault();
  setError("enter-error", "");
  const code = $("enter-code").value.trim().toLowerCase();
  if (!/^[a-z0-9]+$/.test(code)) {
    setError("enter-error", "모임 코드는 영문 소문자와 숫자만 입력해 주세요.");
    return;
  }
  $("enter-code").value = "";
  location.hash = "#/meet/" + code;
});

// ---- 참여 ----
let currentCode = null;
let currentPin = null;
let pinVisible = false;

function resetPinBox() {
  currentPin = null;
  pinVisible = false;
  $("organizer-pin-box").hidden = true;
  $("organizer-pin-value").textContent = "****";
  $("toggle-pin-btn").textContent = "보기";
  $("copy-pin-msg").textContent = "";
  $("organizer-code-value").textContent = "";
  $("copy-code-msg").textContent = "";
}

function copyPinFallback(text) {
  const temp = document.createElement("textarea");
  temp.value = text;
  temp.setAttribute("readonly", "");
  temp.style.position = "fixed";
  temp.style.left = "-9999px";
  document.body.append(temp);
  temp.select();
  const ok = document.execCommand("copy");
  temp.remove();
  return ok;
}

$("toggle-pin-btn").addEventListener("click", () => {
  if (!currentPin) return;
  pinVisible = !pinVisible;
  $("organizer-pin-value").textContent = pinVisible ? currentPin : "****";
  $("toggle-pin-btn").textContent = pinVisible ? "숨기기" : "보기";
});

$("copy-pin-btn").addEventListener("click", async () => {
  if (!currentPin) return;
  let copied = false;
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(currentPin);
      copied = true;
    } catch (_) {
      copied = false;
    }
  }
  if (!copied) {
    copied = copyPinFallback(currentPin);
  }
  $("copy-pin-msg").textContent = copied
    ? "PIN을 복사했습니다."
    : "보기 버튼을 눌러 직접 복사해 주세요.";
});

$("copy-code-btn").addEventListener("click", async () => {
  const code = $("organizer-code-value").textContent;
  if (!code) return;
  let copied = false;
  // HTTP(S3) 주소에서는 navigator.clipboard가 막히므로 실패하면 execCommand로 되돌립니다.
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(code);
      copied = true;
    } catch (_) {
      copied = false;
    }
  }
  if (!copied) {
    copied = copyPinFallback(code);
  }
  $("copy-code-msg").textContent = copied
    ? "모임 코드를 복사했습니다."
    : "모임 코드를 직접 선택해서 복사해 주세요.";
});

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

  if (mine && mine.pin) {
    if (currentPin !== mine.pin) {
      pinVisible = false;
      $("organizer-pin-value").textContent = "****";
      $("toggle-pin-btn").textContent = "보기";
    }
    currentPin = mine.pin;
    $("organizer-pin-box").hidden = false;
    $("copy-pin-msg").textContent = "";
    if ($("organizer-code-value").textContent !== code) {
      $("copy-code-msg").textContent = "";
    }
    $("organizer-code-value").textContent = code;
  } else {
    resetPinBox();
  }
  return mine;
}

async function openMeeting(code) {
  if (currentCode !== code) {
    resetPinBox();
  }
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
      participant_token: r.participant_token,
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
    resetPinBox();
    resetVoteState();
    resetSettlementState();
    show("view-create");
  }
}

initTimeVote(openMeeting);
initSettlement();
initAdmin(openMeeting);
window.addEventListener("hashchange", route);
route();
