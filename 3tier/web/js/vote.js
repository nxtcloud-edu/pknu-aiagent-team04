// 시간 투표 및 정렬 결과 화면
import { addTimeSlot, saveTimeVotes } from "./api.js";

const $ = (id) => document.getElementById(id);

let currentMeeting = null;
let currentMine = null;
let refreshCallback = null;

function setVoteError(message) {
  $("vote-error").textContent = message || "";
}

function makeBadge(slot, totalParticipants) {
  const span = document.createElement("span");
  const allAvailable =
    totalParticipants > 0 &&
    slot.unavailable_count === 0 &&
    slot.available_count === totalParticipants;

  if (allAvailable) {
    span.className = "badge badge-ok";
    span.textContent = "전원 가능";
  } else if (slot.unavailable_count === 0) {
    span.className = "badge badge-ok";
    span.textContent = `불가 0명 · 가능 ${slot.available_count}명`;
  } else {
    span.className = "badge badge-warn";
    span.textContent = `불가 ${slot.unavailable_count}명 · 가능 ${slot.available_count}명`;
  }
  return span;
}

async function handleVote(slotId, available) {
  if (!currentMeeting || !currentMine) return;
  setVoteError("");
  try {
    await saveTimeVotes(currentMeeting.meeting_code, currentMine.participant_id, [
      { slot_id: slotId, available },
    ]);
    if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
  } catch (err) {
    setVoteError(err.message);
  }
}

export function initTimeVote(onRefresh) {
  refreshCallback = onRefresh;
  $("add-slot-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!currentMeeting || !currentMine) return;
    setVoteError("");

    const dateVal = $("slot-date").value;
    const timeVal = $("slot-time").value;
    if (!dateVal || !timeVal) {
      setVoteError("날짜와 시간을 모두 골라 주세요.");
      return;
    }

    const slotLabel = `${dateVal} ${timeVal}`;
    try {
      await addTimeSlot(currentMeeting.meeting_code, currentMine.participant_id, slotLabel);
      $("slot-time").value = "";
      if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
    } catch (err) {
      setVoteError(err.message);
    }
  });
}

export function renderTimeVote(meeting, mine) {
  currentMeeting = meeting;
  currentMine = mine;
  setVoteError("");

  const isConfirmed = Boolean(meeting.confirmed_time);
  const banner = $("confirmed-time-banner");
  banner.hidden = !isConfirmed;
  if (isConfirmed) {
    banner.textContent = `확정된 시간: ${meeting.confirmed_time} (확정 후에는 투표를 바꿀 수 없습니다)`;
  }

  $("add-slot-form").hidden = !mine || isConfirmed;

  const hint = $("vote-hint");
  if (!mine && !isConfirmed) {
    hint.hidden = false;
    hint.textContent = "위에서 닉네임으로 먼저 참여하면 후보 시간 추가와 투표를 할 수 있습니다.";
  } else {
    hint.hidden = true;
    hint.textContent = "";
  }

  const list = $("time-slots-list");
  list.replaceChildren();

  const slots = meeting.time_slots || [];
  if (slots.length === 0) {
    const empty = document.createElement("li");
    empty.className = "muted";
    empty.textContent = "아직 등록된 후보 시간이 없습니다.";
    list.append(empty);
    return;
  }

  for (const slot of slots) {
    const li = document.createElement("li");
    li.className = "slot-card";

    const header = document.createElement("div");
    header.className = "slot-header";

    const label = document.createElement("strong");
    label.textContent = slot.slot_label;
    header.append(label, makeBadge(slot, meeting.participants.length));
    li.append(header);

    const detail = document.createElement("div");
    detail.className = "slot-detail";
    const okText = slot.available_names.length ? slot.available_names.join(", ") : "없음";
    const noText = slot.unavailable_names.length ? slot.unavailable_names.join(", ") : "없음";
    detail.textContent = `가능: ${okText} / 불가: ${noText}`;
    li.append(detail);

    if (mine && !isConfirmed) {
      const myVote = slot.votes ? slot.votes[mine.nickname] : undefined;
      const actions = document.createElement("div");
      actions.className = "vote-buttons";

      const yesBtn = document.createElement("button");
      yesBtn.type = "button";
      yesBtn.className = myVote === true ? "vote-btn active-yes" : "vote-btn";
      yesBtn.textContent = "가능";
      yesBtn.addEventListener("click", () => handleVote(slot.id, true));

      const noBtn = document.createElement("button");
      noBtn.type = "button";
      noBtn.className = myVote === false ? "vote-btn active-no" : "vote-btn";
      noBtn.textContent = "불가";
      noBtn.addEventListener("click", () => handleVote(slot.id, false));

      actions.append(yesBtn, noBtn);
      li.append(actions);
    }

    list.append(li);
  }
}
