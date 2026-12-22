// 시간 투표, 장소 투표, 최종 확정 화면
import {
  addPlace,
  addTimeSlot,
  confirmMeeting,
  savePlaceVote,
  saveTimeVotes,
} from "./api.js";

const $ = (id) => document.getElementById(id);

let currentMeeting = null;
let currentMine = null;
let refreshCallback = null;

function setVoteError(message) {
  $("vote-error").textContent = message || "";
}

function setPlaceError(message) {
  $("place-error").textContent = message || "";
}

function setConfirmError(message) {
  $("confirm-error").textContent = message || "";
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

async function handlePlaceVote(placeId, voted) {
  if (!currentMeeting || !currentMine) return;
  setPlaceError("");
  try {
    await savePlaceVote(currentMeeting.meeting_code, currentMine.participant_id, placeId, voted);
    if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
  } catch (err) {
    setPlaceError(err.message);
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

  $("add-place-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!currentMeeting || !currentMine) return;
    setPlaceError("");

    const placeName = $("place-name").value.trim();
    if (!placeName) {
      setPlaceError("후보 장소를 적어 주세요.");
      return;
    }

    try {
      await addPlace(currentMeeting.meeting_code, currentMine.participant_id, placeName);
      $("place-name").value = "";
      if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
    } catch (err) {
      setPlaceError(err.message);
    }
  });

  $("confirm-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!currentMeeting) return;
    setConfirmError("");

    const confirmedTime = $("confirm-time").value.trim();
    const confirmedPlace = $("confirm-place").value.trim();
    const pin = $("confirm-pin").value.trim();
    if (!confirmedTime || !confirmedPlace || !pin) {
      setConfirmError("확정 시간, 확정 장소, PIN을 모두 적어 주세요.");
      return;
    }

    try {
      await confirmMeeting(currentMeeting.meeting_code, pin, confirmedTime, confirmedPlace);
      $("confirm-pin").value = "";
      if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
    } catch (err) {
      setConfirmError(err.message);
    }
  });
}

function renderPlaces(meeting, mine, isConfirmed) {
  $("add-place-form").hidden = !mine || isConfirmed;

  const list = $("places-list");
  list.replaceChildren();

  const places = meeting.places || [];
  if (places.length === 0) {
    const empty = document.createElement("li");
    empty.className = "muted";
    empty.textContent = "아직 등록된 후보 장소가 없습니다.";
    list.append(empty);
    return;
  }

  for (const place of places) {
    const li = document.createElement("li");
    li.className = "slot-card";

    const header = document.createElement("div");
    header.className = "slot-header";

    const label = document.createElement("strong");
    label.textContent = place.place_name;

    const badge = document.createElement("span");
    badge.className = place.vote_count > 0 ? "badge badge-ok" : "badge";
    badge.textContent = `${place.vote_count}표`;

    header.append(label, badge);
    li.append(header);

    const detail = document.createElement("div");
    detail.className = "slot-detail";
    detail.textContent = place.voter_names.length
      ? `투표: ${place.voter_names.join(", ")}`
      : "아직 투표한 사람이 없습니다.";
    li.append(detail);

    if (mine && !isConfirmed) {
      const votedByMe = place.voter_names.includes(mine.nickname);
      const actions = document.createElement("div");
      actions.className = "vote-buttons";

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = votedByMe ? "vote-btn active-yes" : "vote-btn";
      btn.textContent = votedByMe ? "투표함 (취소)" : "여기 좋아요";
      btn.addEventListener("click", () => handlePlaceVote(place.id, !votedByMe));

      actions.append(btn);
      li.append(actions);
    }

    list.append(li);
  }
}

export function renderTimeVote(meeting, mine) {
  currentMeeting = meeting;
  currentMine = mine;
  setVoteError("");
  setPlaceError("");
  setConfirmError("");

  const isConfirmed = Boolean(meeting.confirmed_time || meeting.confirmed_place);
  const banner = $("confirmed-time-banner");
  banner.hidden = !isConfirmed;
  if (isConfirmed) {
    banner.textContent =
      `확정 결과 — 시간: ${meeting.confirmed_time || "-"} / 장소: ${meeting.confirmed_place || "-"} ` +
      "(확정 후에는 투표를 바꿀 수 없습니다)";
  }

  $("add-slot-form").hidden = !mine || isConfirmed;

  const hint = $("vote-hint");
  if (!mine && !isConfirmed) {
    hint.hidden = false;
    hint.textContent = "위에서 닉네임으로 먼저 참여하면 후보 추가와 투표를 할 수 있습니다.";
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
  } else {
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

  renderPlaces(meeting, mine, isConfirmed);

  // 확정 전이면 등록된 시간·장소 후보 중에서 고르도록 드롭다운을 채웁니다.
  $("confirm-section").hidden = isConfirmed;
  if (!isConfirmed) {
    const places = meeting.places || [];
    const timeSelect = $("confirm-time");
    const placeSelect = $("confirm-place");
    const prevTime = timeSelect.value;
    const prevPlace = placeSelect.value;

    timeSelect.replaceChildren();
    for (const slot of slots) {
      const opt = document.createElement("option");
      opt.value = slot.slot_label;
      opt.textContent = `${slot.slot_label} (불가 ${slot.unavailable_count}명 · 가능 ${slot.available_count}명)`;
      timeSelect.append(opt);
    }
    if (prevTime && slots.some((s) => s.slot_label === prevTime)) {
      timeSelect.value = prevTime;
    }

    placeSelect.replaceChildren();
    for (const place of places) {
      const opt = document.createElement("option");
      opt.value = place.place_name;
      opt.textContent = `${place.place_name} (${place.vote_count}표)`;
      placeSelect.append(opt);
    }
    if (prevPlace && places.some((p) => p.place_name === prevPlace)) {
      placeSelect.value = prevPlace;
    }

    const ready = slots.length > 0 && places.length > 0;
    $("confirm-empty-hint").hidden = ready;
    $("confirm-form").hidden = !ready;

    if (mine && mine.pin && !$("confirm-pin").value) {
      $("confirm-pin").value = mine.pin;
    }
  }
}
