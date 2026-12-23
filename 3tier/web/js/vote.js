// 시간 투표, 장소 투표, 최종 확정 화면
import {
  addPlace,
  addTimeSlot,
  confirmMeeting,
  deletePlace,
  deleteTimeSlot,
  exportMeeting,
  savePlaceVote,
  saveTimeVotes,
  updatePlace,
  updateTimeSlot,
} from "./api.js";

const $ = (id) => document.getElementById(id);

let currentMeeting = null;
let currentMine = null;
let refreshCallback = null;
let lastMeetingCode = null;

function setVoteError(message) {
  $("vote-error").textContent = message || "";
}

function setPlaceError(message) {
  $("place-error").textContent = message || "";
}

function setConfirmError(message) {
  $("confirm-error").textContent = message || "";
}

function setExportMessage(message, error) {
  $("export-msg").textContent = message || "";
  $("export-error").textContent = error || "";
}

async function fetchExportText() {
  const pin = $("export-pin").value.trim();
  if (!pin) {
    throw new Error("총무 PIN 4자리를 입력해 주세요.");
  }
  const data = await exportMeeting(currentMeeting.meeting_code, pin);
  const text = JSON.stringify(data, null, 2);
  const preview = $("export-preview");
  preview.value = text;
  preview.hidden = false;
  return text;
}

function copyTextFallback(text) {
  const preview = $("export-preview");
  preview.value = text;
  preview.hidden = false;
  preview.focus();
  preview.select();
  return document.execCommand("copy");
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
    await saveTimeVotes(currentMeeting.meeting_code, currentMine.participant_token, [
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
    await savePlaceVote(currentMeeting.meeting_code, currentMine.participant_token, placeId, voted);
    if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
  } catch (err) {
    setPlaceError(err.message);
  }
}

// 총무 전용 수정/삭제 버튼. localStorage에 PIN이 있는 브라우저에서만 보입니다.
// 서버가 X-Meeting-Pin으로 다시 확인하므로 버튼은 편의 기능일 뿐입니다.
async function runAdminAction(action, setError) {
  setError("");
  try {
    await action();
    if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
  } catch (err) {
    setError(err.message);
  }
}

function makeAdminButtons(editLabel, onEdit, onDelete) {
  const box = document.createElement("div");
  box.className = "card-admin";
  const edit = document.createElement("button");
  edit.type = "button";
  edit.className = "vote-btn mini-btn";
  edit.textContent = "수정";
  edit.setAttribute("aria-label", `${editLabel} 수정`);
  edit.addEventListener("click", onEdit);
  const del = document.createElement("button");
  del.type = "button";
  del.className = "vote-btn mini-btn";
  del.textContent = "삭제";
  del.setAttribute("aria-label", `${editLabel} 삭제`);
  del.addEventListener("click", onDelete);
  box.append(edit, del);
  return box;
}

function slotAdminButtons(slot) {
  const code = currentMeeting.meeting_code;
  const pin = currentMine.pin;
  return makeAdminButtons(
    slot.slot_label,
    () => {
      const next = window.prompt("새 후보 시간 (예: 2026-12-26 18:00)", slot.slot_label);
      if (next === null || !next.trim() || next.trim() === slot.slot_label) return;
      runAdminAction(() => updateTimeSlot(code, pin, slot.id, next.trim()), setVoteError);
    },
    () => {
      if (!window.confirm(`후보 시간 "${slot.slot_label}"을(를) 지울까요? 이 시간의 투표도 함께 지워집니다.`)) return;
      runAdminAction(() => deleteTimeSlot(code, pin, slot.id), setVoteError);
    }
  );
}

function placeAdminButtons(place) {
  const code = currentMeeting.meeting_code;
  const pin = currentMine.pin;
  return makeAdminButtons(
    place.place_name,
    () => {
      const next = window.prompt("새 후보 장소", place.place_name);
      if (next === null || !next.trim() || next.trim() === place.place_name) return;
      runAdminAction(() => updatePlace(code, pin, place.id, next.trim()), setPlaceError);
    },
    () => {
      if (!window.confirm(`후보 장소 "${place.place_name}"을(를) 지울까요? 이 장소의 투표도 함께 지워집니다.`)) return;
      runAdminAction(() => deletePlace(code, pin, place.id), setPlaceError);
    }
  );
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
      await addTimeSlot(currentMeeting.meeting_code, currentMine.participant_token, slotLabel);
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
      await addPlace(currentMeeting.meeting_code, currentMine.participant_token, placeName);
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

  $("copy-export-btn").addEventListener("click", async () => {
    if (!currentMeeting) return;
    setExportMessage("", "");
    try {
      const text = await fetchExportText();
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
        copied = copyTextFallback(text);
      }
      setExportMessage(
        copied ? "결과 JSON을 복사했습니다." : "아래 상자에서 직접 선택해 복사해 주세요.",
        ""
      );
    } catch (err) {
      setExportMessage("", err.message);
    }
  });

  $("download-export-btn").addEventListener("click", async () => {
    if (!currentMeeting) return;
    setExportMessage("", "");
    try {
      const text = await fetchExportText();
      const blob = new Blob([text], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `meeting-${currentMeeting.meeting_code}.json`;
      document.body.append(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setExportMessage("JSON 파일을 다운로드했습니다.", "");
    } catch (err) {
      setExportMessage("", err.message);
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

    if (mine && mine.pin && !isConfirmed) {
      li.append(placeAdminButtons(place));
    }
    list.append(li);
  }
}

export function resetVoteState() {
  currentMeeting = null;
  currentMine = null;
  lastMeetingCode = null;
  $("export-details").open = false;
  $("export-details").hidden = true;
  $("export-preview").value = "";
  $("export-preview").hidden = true;
  $("export-pin").value = "";
  $("confirm-pin").value = "";
  $("slot-date").value = "";
  $("slot-time").value = "";
  $("place-name").value = "";
  $("confirm-details").open = false;
  $("vote-results-summary").hidden = true;
  $("vote-results-details").open = true;
  setVoteError("");
  setPlaceError("");
  setConfirmError("");
  setExportMessage("", "");
}

export function renderTimeVote(meeting, mine) {
  if (meeting.meeting_code !== lastMeetingCode) {
    resetVoteState();
    lastMeetingCode = meeting.meeting_code;
  }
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

  $("export-details").hidden = !isConfirmed;
  setExportMessage("", "");
  if (isConfirmed && mine && mine.pin && !$("export-pin").value) {
    $("export-pin").value = mine.pin;
  }

  // 시간·장소가 확정된 이후에는 투표 영역을 토글로 접어 둡니다.
  $("vote-results-summary").hidden = !isConfirmed;
  $("vote-results-details").open = !isConfirmed;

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

      if (mine && mine.pin && !isConfirmed) {
        li.append(slotAdminButtons(slot));
      }
      list.append(li);
    }
  }

  renderPlaces(meeting, mine, isConfirmed);

  // 확정 전이면 정렬된 1위 후보가 기본 선택되도록 드롭다운을 채웁니다.
  $("confirm-section").hidden = isConfirmed;
  if (!isConfirmed) {
    const places = meeting.places || [];
    const timeSelect = $("confirm-time");
    const placeSelect = $("confirm-place");

    timeSelect.replaceChildren();
    for (const slot of slots) {
      const opt = document.createElement("option");
      opt.value = slot.slot_label;
      opt.textContent = `${slot.slot_label} (불가 ${slot.unavailable_count}명 · 가능 ${slot.available_count}명)`;
      timeSelect.append(opt);
    }
    if (slots.length > 0) {
      timeSelect.value = slots[0].slot_label;
    }

    placeSelect.replaceChildren();
    for (const place of places) {
      const opt = document.createElement("option");
      opt.value = place.place_name;
      opt.textContent = `${place.place_name} (${place.vote_count}표)`;
      placeSelect.append(opt);
    }
    if (places.length > 0) {
      placeSelect.value = places[0].place_name;
    }

    const ready = slots.length > 0 && places.length > 0;
    $("confirm-empty-hint").hidden = ready;
    $("confirm-form").hidden = !ready;

    if (mine && mine.pin && !$("confirm-pin").value) {
      $("confirm-pin").value = mine.pin;
    }
  }
}
