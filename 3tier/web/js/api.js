// nice_meet 웹 서버 API를 부르는 함수. 형식은 contract/API.md를 따릅니다.
// 서버 주소를 바꾸려면 index.html에서 api.js보다 먼저 window.API_BASE를 정합니다.
const API_BASE = window.API_BASE || "http://127.0.0.1:8080";

async function request(method, path, body) {
  const options = { method, headers: {} };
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

export function addTimeSlot(code, participantId, slotLabel) {
  return request("POST", "/api/meetings/" + encodeURIComponent(code) + "/time-slots", {
    participant_id: participantId,
    slot_label: slotLabel,
  });
}

export function saveTimeVotes(code, participantId, votes) {
  return request("PUT", "/api/meetings/" + encodeURIComponent(code) + "/votes", {
    participant_id: participantId,
    votes,
  });
}
