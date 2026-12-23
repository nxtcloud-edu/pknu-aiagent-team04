// nice_meet 웹 서버 API를 부르는 함수. 형식은 contract/API.md를 따릅니다.
// 서버 주소를 바꾸려면 index.html에서 api.js보다 먼저 window.API_BASE를 정합니다.
const API_BASE =
  window.API_BASE ||
  (["localhost", "127.0.0.1"].includes(location.hostname)
    ? "http://127.0.0.1:8080"
    : "http://3.86.116.43");

async function request(method, path, body, extraHeaders) {
  const options = { method, headers: { ...(extraHeaders || {}) } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(API_BASE + path, options);
  } catch (e) {
    throw new Error("서버에 연결할 수 없습니다. 서버가 켜져 있는지 확인해 주세요.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "요청에 실패했습니다.");
  return data;
}

export function createMeeting(title, organizer) {
  return request("POST", "/api/meetings", { title, organizer });
}

export function getMeeting(code) {
  return request("GET", "/api/meetings/" + encodeURIComponent(code));
}

export function joinMeeting(code, nickname) {
  return request("POST", "/api/meetings/" + encodeURIComponent(code) + "/participants", { nickname });
}

export function addTimeSlot(code, participantToken, slotLabel) {
  return request("POST", "/api/meetings/" + encodeURIComponent(code) + "/time-slots", {
    participant_token: participantToken,
    slot_label: slotLabel,
  });
}

export function saveTimeVotes(code, participantToken, votes) {
  return request("PUT", "/api/meetings/" + encodeURIComponent(code) + "/votes", {
    participant_token: participantToken,
    votes,
  });
}

export function addPlace(code, participantToken, placeName) {
  return request("POST", "/api/meetings/" + encodeURIComponent(code) + "/places", {
    participant_token: participantToken,
    place_name: placeName,
  });
}

export function savePlaceVote(code, participantToken, placeId, voted) {
  return request("PUT", "/api/meetings/" + encodeURIComponent(code) + "/place-votes", {
    participant_token: participantToken,
    place_id: placeId,
    voted,
  });
}

export function confirmMeeting(code, pin, confirmedTime, confirmedPlace) {
  return request(
    "POST",
    "/api/meetings/" + encodeURIComponent(code) + "/confirm",
    { confirmed_time: confirmedTime, confirmed_place: confirmedPlace },
    { "X-Meeting-Pin": pin }
  );
}

export function exportMeeting(code, pin) {
  return request(
    "GET",
    "/api/meetings/" + encodeURIComponent(code) + "/export",
    undefined,
    { "X-Meeting-Pin": pin }
  );
}

export function getSettlement(code, name) {
  const query = name ? "?name=" + encodeURIComponent(name) : "";
  return request("GET", "/api/meetings/" + encodeURIComponent(code) + "/settlement" + query);
}

export function updateBankAccount(code, pin, bankAccount) {
  return request(
    "PATCH",
    "/api/meetings/" + encodeURIComponent(code) + "/bank-account",
    { bank_account: bankAccount },
    { "X-Meeting-Pin": pin }
  );
}

export function updatePayment(code, pin, name, paid) {
  return request(
    "PATCH",
    "/api/meetings/" + encodeURIComponent(code) + "/payments",
    { name, paid },
    { "X-Meeting-Pin": pin }
  );
}

export function updateTimeSlot(code, pin, slotId, slotLabel) {
  return request(
    "PATCH",
    "/api/meetings/" + encodeURIComponent(code) + "/time-slots/" + encodeURIComponent(slotId),
    { slot_label: slotLabel },
    { "X-Meeting-Pin": pin }
  );
}

export function deleteTimeSlot(code, pin, slotId) {
  return request(
    "DELETE",
    "/api/meetings/" + encodeURIComponent(code) + "/time-slots/" + encodeURIComponent(slotId),
    undefined,
    { "X-Meeting-Pin": pin }
  );
}

export function updatePlace(code, pin, placeId, placeName) {
  return request(
    "PATCH",
    "/api/meetings/" + encodeURIComponent(code) + "/places/" + encodeURIComponent(placeId),
    { place_name: placeName },
    { "X-Meeting-Pin": pin }
  );
}

export function deletePlace(code, pin, placeId) {
  return request(
    "DELETE",
    "/api/meetings/" + encodeURIComponent(code) + "/places/" + encodeURIComponent(placeId),
    undefined,
    { "X-Meeting-Pin": pin }
  );
}