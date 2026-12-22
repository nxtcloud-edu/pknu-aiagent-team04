// PIN으로 여는 총무 관리 화면(계좌번호 저장, 입금 체크). 6단계.
import { updateBankAccount, updatePayment } from "./api.js";

const $ = (id) => document.getElementById(id);

let currentData = null;
let refreshCallback = null;

function formatWon(amount) {
  return Number(amount || 0).toLocaleString("ko-KR") + "원";
}

function setAdminError(message) {
  $("admin-error").textContent = message || "";
}

function getPin() {
  const pin = $("admin-pin").value.trim();
  if (!pin) {
    throw new Error("총무 PIN 4자리를 입력해 주세요.");
  }
  return pin;
}

export function resetAdminState() {
  currentData = null;
  $("admin-pin").value = "";
  $("admin-bank-account").value = "";
  $("admin-account-msg").textContent = "";
  $("admin-error").textContent = "";
  $("admin-payments-list").replaceChildren();
  $("admin-settlement-details").open = false;
}

export function initAdmin(onRefresh) {
  refreshCallback = onRefresh;

  $("admin-account-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!currentData) return;
    setAdminError("");
    $("admin-account-msg").textContent = "";

    const account = $("admin-bank-account").value.trim();
    if (!account) {
      setAdminError("계좌번호를 적어 주세요.");
      return;
    }

    try {
      const pin = getPin();
      await updateBankAccount(currentData.meeting_code, pin, account);
      $("admin-account-msg").textContent = "계좌번호를 저장했습니다.";
      if (refreshCallback) await refreshCallback(currentData.meeting_code);
    } catch (err) {
      setAdminError(err.message);
    }
  });
}

export function renderAdmin(data, mine) {
  currentData = data;
  setAdminError("");

  if (mine && mine.pin) {
    if (!$("admin-pin").value) {
      $("admin-pin").value = mine.pin;
    }
  } else {
    $("admin-settlement-details").open = false;
  }
  if (data.bank_account && !$("admin-bank-account").value) {
    $("admin-bank-account").value = data.bank_account;
  }

  const list = $("admin-payments-list");
  list.replaceChildren();
  const members = data.member_summary || [];
  $("admin-payments-empty").hidden = members.length > 0;
  for (const m of members) {
    const li = document.createElement("li");
    li.className = "slot-card";

    const row = document.createElement("div");
    row.className = "slot-header";

    const info = document.createElement("strong");
    info.textContent = `${m.name} · ${formatWon(m.total_due)}`;

    if (m.name === data.organizer) {
      const badge = document.createElement("span");
      badge.className = "badge badge-organizer";
      badge.textContent = "총무(결제자)";
      row.append(info, badge);
    } else {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = m.paid ? "vote-btn active-yes" : "vote-btn";
      btn.textContent = m.paid ? "입금 완료" : "미입금";
      btn.addEventListener("click", async () => {
        setAdminError("");
        try {
          const pin = getPin();
          await updatePayment(data.meeting_code, pin, m.name, !m.paid);
          if (refreshCallback) await refreshCallback(data.meeting_code);
        } catch (err) {
          setAdminError(err.message);
        }
      });
      row.append(info, btn);
    }

    li.append(row);
    list.append(li);
  }
}
