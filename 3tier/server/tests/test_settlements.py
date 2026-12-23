import os
import sys
import tempfile
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import app as app_module  # noqa: E402
import db  # noqa: E402


class SettlementTestCase(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.environ["SQLITE_PATH"] = self.db_path
        self.app = app_module.create_app()
        self.client = self.app.test_client()

        res = self.client.post(
            "/api/meetings",
            json={"title": "종강 모임", "organizer": "총무"},
        )
        data = res.get_json()
        self.code = data["meeting_code"]
        self.pin = data["pin"]

        for name in ("민수", "지연"):
            r = self.client.post(
                f"/api/meetings/{self.code}/participants",
                json={"nickname": name},
            )
            self.assertEqual(r.status_code, 201)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_receive_validate_and_get_settlement(self):
        # 정산 등록 전 조회 -> 404
        before = self.client.get(f"/api/meetings/{self.code}/settlement")
        self.assertEqual(before.status_code, 404)

        payload = {
            "bank_account": "카카오뱅크 3333-01-1234567",
            "expenses": [
                {
                    "item": "1차 삼겹살",
                    "total_amount": 10000,
                    "targets": ["민수", "지연", "총무"],
                    "per_person_amount": 3334,
                },
                {
                    "item": "2차 카페",
                    "total_amount": 10000,
                    "targets": ["지연", "총무"],
                    "per_person_amount": 5000,
                },
            ],
            "member_summary": [
                {"name": "민수", "total_due": 3334, "paid": False},
                {"name": "지연", "total_due": 8334, "paid": False},
                {"name": "총무", "total_due": 8334, "paid": True},
            ],
        }

        res = self.client.post(
            f"/api/meetings/{self.code}/settlement",
            headers={"X-Meeting-Pin": self.pin},
            json=payload,
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["bank_account"], "카카오뱅크 3333-01-1234567")
        self.assertNotIn("total_remainder", body)

        # 내 정산 보기 (?name=지연)
        my = self.client.get(f"/api/meetings/{self.code}/settlement?name=지연")
        self.assertEqual(my.status_code, 200)
        my_data = my.get_json()["my_settlement"]
        self.assertEqual(my_data["total_due"], 8334)
        self.assertFalse(my_data["paid"])
        self.assertFalse(my_data["is_organizer"])
        self.assertEqual(len(my_data["items"]), 2)

        # 명단에 없는 이름 조회 -> 400
        bad_name = self.client.get(f"/api/meetings/{self.code}/settlement?name=유령")
        self.assertEqual(bad_name.status_code, 400)

    def test_settlement_validation_errors(self):
        # 1) 명단에 없는 이름 -> 400
        bad_target = self.client.post(
            f"/api/meetings/{self.code}/settlement",
            headers={"X-Meeting-Pin": self.pin},
            json={
                "expenses": [
                    {
                        "item": "1차",
                        "total_amount": 10000,
                        "targets": ["민수", "외부인"],
                        "per_person_amount": 5000,
                    }
                ],
                "member_summary": [
                    {"name": "민수", "total_due": 5000, "paid": False},
                    {"name": "외부인", "total_due": 5000, "paid": False},
                ],
            },
        )
        self.assertEqual(bad_target.status_code, 400)

        # 2) 올림 계산 불일치 (10000 / 3 -> 3333 입력 시 400)
        bad_ceil = self.client.post(
            f"/api/meetings/{self.code}/settlement",
            headers={"X-Meeting-Pin": self.pin},
            json={
                "expenses": [
                    {
                        "item": "1차",
                        "total_amount": 10000,
                        "targets": ["민수", "지연", "총무"],
                        "per_person_amount": 3333,
                    }
                ],
                "member_summary": [
                    {"name": "민수", "total_due": 3333, "paid": False},
                    {"name": "지연", "total_due": 3333, "paid": False},
                    {"name": "총무", "total_due": 3333, "paid": True},
                ],
            },
        )
        self.assertEqual(bad_ceil.status_code, 400)

        # 3) 개인 합계 불일치 -> 400
        bad_sum = self.client.post(
            f"/api/meetings/{self.code}/settlement",
            headers={"X-Meeting-Pin": self.pin},
            json={
                "expenses": [
                    {
                        "item": "1차",
                        "total_amount": 10000,
                        "targets": ["민수", "지연"],
                        "per_person_amount": 5000,
                    }
                ],
                "member_summary": [
                    {"name": "민수", "total_due": 6000, "paid": False},
                    {"name": "지연", "total_due": 5000, "paid": False},
                ],
            },
        )
        self.assertEqual(bad_sum.status_code, 400)

    def test_resend_settlement_preserves_or_resets_paid(self):
        first = {
            "expenses": [
                {
                    "item": "1차",
                    "total_amount": 30000,
                    "targets": ["민수", "지연", "총무"],
                    "per_person_amount": 10000,
                }
            ],
            "member_summary": [
                {"name": "민수", "total_due": 10000, "paid": False},
                {"name": "지연", "total_due": 10000, "paid": False},
                {"name": "총무", "total_due": 10000, "paid": True},
            ],
        }
        self.assertEqual(
            self.client.post(
                f"/api/meetings/{self.code}/settlement",
                headers={"X-Meeting-Pin": self.pin},
                json=first,
            ).status_code,
            200,
        )

        # 민수, 지연 모두 입금 완료 상태로 변경
        conn = db._connect()
        try:
            with conn:
                conn.execute(
                    "UPDATE settlement_members SET paid = 1 WHERE meeting_code = ?",
                    (self.code,),
                )
        finally:
            conn.close()

        # 재전송: 민수는 금액 유지(10000), 지연은 금액 변경(15000)
        second = {
            "expenses": [
                {
                    "item": "1차",
                    "total_amount": 30000,
                    "targets": ["민수", "지연", "총무"],
                    "per_person_amount": 10000,
                },
                {
                    "item": "2차",
                    "total_amount": 10000,
                    "targets": ["지연", "총무"],
                    "per_person_amount": 5000,
                },
            ],
            "member_summary": [
                {"name": "민수", "total_due": 10000, "paid": False},
                {"name": "지연", "total_due": 15000, "paid": False},
                {"name": "총무", "total_due": 15000, "paid": False},
            ],
        }
        res = self.client.post(
            f"/api/meetings/{self.code}/settlement",
            headers={"X-Meeting-Pin": self.pin},
            json=second,
        )
        self.assertEqual(res.status_code, 200)
        members = {m["name"]: m for m in res.get_json()["member_summary"]}
        self.assertTrue(members["민수"]["paid"])     # 금액 동일 -> 입금 상태 유지
        self.assertFalse(members["지연"]["paid"])    # 금액 변경 -> 미입금으로 초기화
        self.assertTrue(members["총무"]["paid"])     # 총무 -> 항상 true

    def test_empty_settlement_rejected_and_keeps_existing(self):
        valid = {
            "expenses": [
                {
                    "item": "1차",
                    "total_amount": 10000,
                    "targets": ["민수", "총무"],
                    "per_person_amount": 5000,
                }
            ],
            "member_summary": [
                {"name": "민수", "total_due": 5000, "paid": False},
                {"name": "총무", "total_due": 5000, "paid": True},
            ],
        }
        self.assertEqual(
            self.client.post(
                f"/api/meetings/{self.code}/settlement",
                headers={"X-Meeting-Pin": self.pin},
                json=valid,
            ).status_code,
            200,
        )

        # 빈 expenses 또는 빈 member_summary -> 400
        empty_exp = self.client.post(
            f"/api/meetings/{self.code}/settlement",
            headers={"X-Meeting-Pin": self.pin},
            json={"expenses": [], "member_summary": []},
        )
        self.assertEqual(empty_exp.status_code, 400)

        empty_mem = self.client.post(
            f"/api/meetings/{self.code}/settlement",
            headers={"X-Meeting-Pin": self.pin},
            json={"expenses": valid["expenses"], "member_summary": []},
        )
        self.assertEqual(empty_mem.status_code, 400)

        # 기존 정산이 그대로 유지되어야 함
        kept = self.client.get(f"/api/meetings/{self.code}/settlement")
        self.assertEqual(kept.status_code, 200)
        self.assertEqual(len(kept.get_json()["expenses"]), 1)

    def test_invalid_types_return_400_not_500(self):
        bad_payloads = [
            # targets가 리스트가 아님
            {
                "expenses": [
                    {"item": "1차", "total_amount": 10000, "targets": "민수", "per_person_amount": 5000}
                ],
                "member_summary": [{"name": "민수", "total_due": 5000, "paid": False}],
            },
            # targets 안에 숫자 / null / dict 포함 (unhashable 포함)
            {
                "expenses": [
                    {"item": "1차", "total_amount": 10000, "targets": [123, None, {}], "per_person_amount": 3334}
                ],
                "member_summary": [{"name": "민수", "total_due": 3334, "paid": False}],
            },
            # targets 안에 빈 문자열 포함
            {
                "expenses": [
                    {"item": "1차", "total_amount": 10000, "targets": ["", "민수"], "per_person_amount": 5000}
                ],
                "member_summary": [{"name": "민수", "total_due": 5000, "paid": False}],
            },
            # expenses 원소가 dict가 아님
            {
                "expenses": ["1차"],
                "member_summary": [{"name": "민수", "total_due": 5000, "paid": False}],
            },
            # member_summary의 name이 dict (unhashable)
            {
                "expenses": [
                    {"item": "1차", "total_amount": 10000, "targets": ["민수", "총무"], "per_person_amount": 5000}
                ],
                "member_summary": [{"name": {"bad": 1}, "total_due": 5000, "paid": False}],
            },
        ]
        for payload in bad_payloads:
            res = self.client.post(
                f"/api/meetings/{self.code}/settlement",
                headers={"X-Meeting-Pin": self.pin},
                json=payload,
            )
            self.assertEqual(res.status_code, 400, f"Expected 400 for {payload}")

    def test_bank_account_and_payment_toggle(self):
        # 정산 먼저 등록
        payload = {
            "expenses": [
                {
                    "item": "1차",
                    "total_amount": 20000,
                    "targets": ["민수", "총무"],
                    "per_person_amount": 10000,
                }
            ],
            "member_summary": [
                {"name": "민수", "total_due": 10000, "paid": False},
                {"name": "총무", "total_due": 10000, "paid": True},
            ],
        }
        self.assertEqual(
            self.client.post(
                f"/api/meetings/{self.code}/settlement",
                headers={"X-Meeting-Pin": self.pin},
                json=payload,
            ).status_code,
            200,
        )

        # 계좌번호 저장 (틀린 PIN -> 403, 맞는 PIN -> 200)
        wrong_pin = "0000" if self.pin != "0000" else "9999"
        self.assertEqual(
            self.client.patch(
                f"/api/meetings/{self.code}/bank-account",
                headers={"X-Meeting-Pin": wrong_pin},
                json={"bank_account": "카카오뱅크 3333-01-1234567"},
            ).status_code,
            403,
        )
        acc = self.client.patch(
            f"/api/meetings/{self.code}/bank-account",
            headers={"X-Meeting-Pin": self.pin},
            json={"bank_account": "카카오뱅크 3333-01-1234567"},
        )
        self.assertEqual(acc.status_code, 200)
        self.assertEqual(acc.get_json()["bank_account"], "카카오뱅크 3333-01-1234567")

        # 총무 본인 입금 상태 변경 차단 -> 400
        org_pay = self.client.patch(
            f"/api/meetings/{self.code}/payments",
            headers={"X-Meeting-Pin": self.pin},
            json={"name": "총무", "paid": False},
        )
        self.assertEqual(org_pay.status_code, 400)

        # 민수 입금 완료로 변경 -> 200
        pay_true = self.client.patch(
            f"/api/meetings/{self.code}/payments",
            headers={"X-Meeting-Pin": self.pin},
            json={"name": "민수", "paid": True},
        )
        self.assertEqual(pay_true.status_code, 200)
        members = {m["name"]: m for m in pay_true.get_json()["member_summary"]}
        self.assertTrue(members["민수"]["paid"])
        self.assertEqual(pay_true.get_json()["bank_account"], "카카오뱅크 3333-01-1234567")

        # 민수 미입금으로 되돌리기 -> 200
        pay_false = self.client.patch(
            f"/api/meetings/{self.code}/payments",
            headers={"X-Meeting-Pin": self.pin},
            json={"name": "민수", "paid": False},
        )
        self.assertEqual(pay_false.status_code, 200)
        members_after = {m["name"]: m for m in pay_false.get_json()["member_summary"]}
        self.assertFalse(members_after["민수"]["paid"])


if __name__ == "__main__":
    unittest.main()
