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

// ---- 총무 전용 수정/삭제 (연필·휴지통 아이콘) ----
// localStorage에 PIN이 있는 브라우저에서만 보입니다. 서버가 X-Meeting-Pin으로 다시 확인하므로 버튼은 편의 기능입니다.
const ICON_EDIT =
  '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>';
const ICON_DELETE =
  '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>';

const SLOT_ADD_TEXT = "후보 시간 추가";
const SLOT_EDIT_TEXT = "후보 시간 수정";
const PLACE_ADD_TEXT = "후보 장소 추가";
const PLACE_EDIT_TEXT = "후보 장소 수정";

// 수정 중인 후보의 id. null이면 추가 모드입니다.
let editingSlotId = null;
let editingPlaceId = null;

function resetSlotEdit() {
  editingSlotId = null;
  $("slot-date").value = "";
  $("slot-time").value = "";
  $("slot-submit").textContent = SLOT_ADD_TEXT;
  $("slot-cancel").hidden = true;
  $("add-slot-form").classList.remove("editing");
}

function resetPlaceEdit() {
  editingPlaceId = null;
  $("place-name").value = "";
  $("place-submit").textContent = PLACE_ADD_TEXT;
  $("place-cancel").hidden = true;
  $("add-place-form").classList.remove("editing");
}

function focusForm(formId, fieldId) {
  $(formId).scrollIntoView({ behavior: "smooth", block: "center" });
  $(fieldId).focus({ preventScroll: true });
}

function startSlotEdit(slot) {
  // 후보 시간은 "2026-12-23 18:00" 모양입니다. 날짜와 시간 칸에 나눠 넣습니다.
  const m = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})/.exec(slot.slot_label);
  if (!m) {
    setVoteError("이 후보 시간은 날짜와 시간으로 나눌 수 없어 수정할 수 없습니다. 삭제 후 다시 추가해 주세요.");
    return;
  }
  setVoteError("");
  editingSlotId = slot.id;
  $("slot-date").value = m[1];
  $("slot-time").value = m[2];
  $("slot-submit").textContent = SLOT_EDIT_TEXT;
  $("slot-cancel").hidden = false;
  $("add-slot-form").classList.add("editing");
  focusForm("add-slot-form", "slot-date");
}

function startPlaceEdit(place) {
  setPlaceError("");
  editingPlaceId = place.id;
  $("place-name").value = place.place_name;
  $("place-submit").textContent = PLACE_EDIT_TEXT;
  $("place-cancel").hidden = false;
  $("add-place-form").classList.add("editing");
  focusForm("add-place-form", "place-name");
}

async function runAdminAction(action, setError) {
  setError("");
  try {
    await action();
    if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
  } catch (err) {
    setError(err.message);
  }
}

function makeIconButton(kind, onClick) {
  const btn = document.createElement("button");
  btn.type = "button";
  const label = kind === "edit" ? "수정" : "삭제";
  btn.className = kind === "edit" ? "icon-btn" : "icon-btn icon-btn-danger";
  btn.setAttribute("aria-label", label);
  btn.title = label;
  btn.innerHTML = kind === "edit" ? ICON_EDIT : ICON_DELETE; // 위의 고정 SVG 문자열만 넣습니다.
  btn.addEventListener("click", onClick);
  return btn;
}

function makeAdminButtons(onEdit, onDelete) {
  const box = document.createElement("div");
  box.className = "card-admin";
  box.append(makeIconButton("edit", onEdit), makeIconButton("delete", onDelete));
  return box;
}

function slotAdminButtons(slot) {
  const code = currentMeeting.meeting_code;
  const pin = currentMine.pin;
  return makeAdminButtons(
    () => startSlotEdit(slot),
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
    () => startPlaceEdit(place),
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
      if (editingSlotId !== null) {
        if (!currentMine.pin) throw new Error("총무 PIN이 이 브라우저에 없어 수정할 수 없습니다.");
        await updateTimeSlot(currentMeeting.meeting_code, currentMine.pin, editingSlotId, slotLabel);
        resetSlotEdit();
      } else {
        await addTimeSlot(currentMeeting.meeting_code, currentMine.participant_token, slotLabel);
        $("slot-time").value = "";
      }
      if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
    } catch (err) {
      setVoteError(err.message);
    }
  });

  $("slot-cancel").addEventListener("click", () => {
    setVoteError("");
    resetSlotEdit();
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
      if (editingPlaceId !== null) {
        if (!currentMine.pin) throw new Error("총무 PIN이 이 브라우저에 없어 수정할 수 없습니다.");
        await updatePlace(currentMeeting.meeting_code, currentMine.pin, editingPlaceId, placeName);
        resetPlaceEdit();
      } else {
        await addPlace(currentMeeting.meeting_code, currentMine.participant_token, placeName);
        $("place-name").value = "";
      }
      if (refreshCallback) await refreshCallback(currentMeeting.meeting_code);
    } catch (err) {
      setPlaceError(err.message);
    }
  });

  $("place-cancel").addEventListener("click", () => {
    setPlaceError("");
    resetPlaceEdit();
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
  resetSlotEdit();
  resetPlaceEdit();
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

  // 확정됐거나 수정 중이던 후보가 사라졌으면 추가 모드로 되돌립니다.
  if (
    editingSlotId !== null &&
    (isConfirmed || !(meeting.time_slots || []).some((s) => s.id === editingSlotId))
  ) {
    resetSlotEdit();
  }
  if (
    editingPlaceId !== null &&
    (isConfirmed || !(meeting.places || []).some((p) => p.id === editingPlaceId))
  ) {
    resetPlaceEdit();
  }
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
