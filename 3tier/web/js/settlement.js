// 내 정산 보기 및 정산 현황판 화면. 5단계.
import { getSettlement } from "./api.js";

const $ = (id) => document.getElementById(id);

let currentCode = null;
let currentOrganizer = null;
let currentParticipants = [];
let lastCode = null;

function formatWon(amount) {
  return Number(amount || 0).toLocaleString("ko-KR") + "원";
}

function makeStatusBadge(name, paid, organizer) {
  const span = document.createElement("span");
  if (name === organizer) {
    span.className = "badge badge-organizer";
    span.textContent = "총무(결제자)";
  } else if (paid) {
    span.className = "badge badge-ok";
    span.textContent = "입금 완료";
  } else {
    span.className = "badge badge-warn";
    span.textContent = "미입금";
  }
  return span;
}

function copyAccountFallback(text) {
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

function renderMyDetail(data) {
  const mine = data.my_settlement;
  const card = $("my-settlement-card");
  if (!mine) {
    card.hidden = true;
    return;
  }
  card.hidden = false;
  $("my-settlement-amount").textContent = `낼 금액: ${formatWon(mine.total_due)}`;

  const badge = makeStatusBadge(mine.name, mine.paid, data.organizer);
  const statusEl = $("my-settlement-status");
  statusEl.className = badge.className;
  statusEl.textContent = badge.textContent;

  const itemsList = $("my-settlement-items");
  itemsList.replaceChildren();
  if (!mine.items || mine.items.length === 0) {
    const li = document.createElement("li");
    li.className = "muted";
    li.textContent = "참여한 사용처가 없습니다.";
    itemsList.append(li);
    return;
  }

  for (const exp of mine.items) {
    const li = document.createElement("li");
    li.textContent = `${exp.item}: ${formatWon(exp.per_person_amount)}`;
    itemsList.append(li);
  }
}

function renderSummary(data, selectedName) {
  $("settlement-section").hidden = false;
  $("settlement-received-at").textContent = `정산 받은 시각: ${data.received_at}`;

  const account = data.bank_account || "";
  const copyBtn = $("copy-account-btn");
  $("copy-account-msg").textContent = "";
  if (account) {
    $("settlement-account-text").textContent = account;
    copyBtn.hidden = false;
  } else {
    $("settlement-account-text").textContent = "계좌번호가 아직 등록되지 않았습니다.";
    copyBtn.hidden = true;
  }

  const targets = (data.member_summary || []).filter((m) => m.name !== data.organizer);
  const paidCount = targets.filter((m) => m.paid).length;
  $("settlement-progress").textContent =
    `총무 제외 ${targets.length}명 중 ${paidCount}명 입금 완료`;

  const membersList = $("settlement-members-list");
  membersList.replaceChildren();
  for (const m of data.member_summary || []) {
    const li = document.createElement("li");
    li.className = "slot-card";

    const header = document.createElement("div");
    header.className = "slot-header";

    const left = document.createElement("strong");
    left.textContent = `${m.name} · ${formatWon(m.total_due)}`;
    header.append(left, makeStatusBadge(m.name, m.paid, data.organizer));
    li.append(header);
    membersList.append(li);
  }

  const select = $("settlement-name-select");
  const prev = select.value;
  const names = currentParticipants.length > 0
    ? currentParticipants
    : (data.member_summary || []).map((m) => m.name);
  select.replaceChildren();
  for (const name of names) {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name === data.organizer ? `${name} (총무)` : name;
    select.append(opt);
  }
  if (selectedName && names.includes(selectedName)) {
    select.value = selectedName;
  } else if (prev && names.includes(prev)) {
    select.value = prev;
  }

  // 정산이 등록된 상태에서는 아래쪽 시간·장소 투표 영역을 접어 둡니다.
  $("vote-results-summary").hidden = false;
  $("vote-results-details").open = false;

  renderMyDetail(data);
}

export function resetSettlementState() {
  currentCode = null;
  currentOrganizer = null;
  currentParticipants = [];
  lastCode = null;
  $("settlement-section").hidden = true;
  $("settlement-received-at").textContent = "";
  $("settlement-account-text").textContent = "";
  $("copy-account-btn").hidden = true;
  $("settlement-progress").textContent = "";
  $("settlement-error").textContent = "";
  $("copy-account-msg").textContent = "";
  $("settlement-name-select").replaceChildren();
  $("my-settlement-card").hidden = true;
  $("settlement-members-list").replaceChildren();
  $("vote-results-summary").hidden = true;
  $("vote-results-details").open = true;
}

export function initSettlement() {
  $("settlement-name-select").addEventListener("change", async () => {
    if (!currentCode) return;
    $("settlement-error").textContent = "";
    const name = $("settlement-name-select").value;
    try {
      const data = await getSettlement(currentCode, name);
      renderMyDetail(data);
    } catch (err) {
      $("settlement-error").textContent = err.message;
    }
  });

  $("copy-account-btn").addEventListener("click", async () => {
    const text = $("settlement-account-text").textContent.trim();
    if (!text) return;
    let copied = false;
    if (navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (_) {
        copied = false;
      }
    }
    if (!copied) {
      copied = copyAccountFallback(text);
    }
    $("copy-account-msg").textContent = copied
      ? "계좌번호를 복사했습니다."
      : "계좌번호를 직접 선택해 복사해 주세요.";
  });
}

export async function loadSettlement(meeting, mine) {
  if (meeting.meeting_code !== lastCode) {
    resetSettlementState();
    lastCode = meeting.meeting_code;
  }
  currentCode = meeting.meeting_code;
  currentOrganizer = meeting.organizer;
  currentParticipants = meeting.participants || [];

  const defaultName =
    (mine && mine.nickname) ||
    (meeting.participants && meeting.participants[0]) ||
    "";

  try {
    const data = await getSettlement(currentCode, defaultName);
    renderSummary(data, defaultName);
  } catch (_) {
    // 아직 정산이 등록되지 않은 모임이면 조용히 숨깁니다.
    $("settlement-section").hidden = true;
  }
}
