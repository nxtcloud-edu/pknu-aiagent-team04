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


class TimeVoteTestCase(unittest.TestCase):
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
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.code = data["meeting_code"]
        self.pin = data["pin"]
        self.organizer_token = data["participant_token"]

        res2 = self.client.post(
            f"/api/meetings/{self.code}/participants",
            json={"nickname": "민수"},
        )
        self.assertEqual(res2.status_code, 201)
        self.minsu_token = res2.get_json()["participant_token"]

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_add_slot_vote_update_and_sort(self):
        # 후보 시간 2개 추가
        s1 = self.client.post(
            f"/api/meetings/{self.code}/time-slots",
            json={"participant_token": self.organizer_token, "slot_label": "2026-12-26 18:00"},
        )
        self.assertEqual(s1.status_code, 201)
        slot1_id = s1.get_json()["id"]

        s2 = self.client.post(
            f"/api/meetings/{self.code}/time-slots",
            json={"participant_token": self.minsu_token, "slot_label": "2026-12-27 18:00"},
        )
        self.assertEqual(s2.status_code, 201)
        slot2_id = s2.get_json()["id"]

        # 중복 시간 추가 차단 (409)
        dup = self.client.post(
            f"/api/meetings/{self.code}/time-slots",
            json={"participant_token": self.organizer_token, "slot_label": "2026-12-26 18:00"},
        )
        self.assertEqual(dup.status_code, 409)

        # 잘못된 참여 토큰 차단 (403)
        bad_token = self.client.put(
            f"/api/meetings/{self.code}/votes",
            json={"participant_token": "invalid-token", "votes": [{"slot_id": slot1_id, "available": True}]},
        )
        self.assertEqual(bad_token.status_code, 403)

        # 총무: 1번 불가, 2번 가능
        v1 = self.client.put(
            f"/api/meetings/{self.code}/votes",
            json={
                "participant_token": self.organizer_token,
                "votes": [
                    {"slot_id": slot1_id, "available": False},
                    {"slot_id": slot2_id, "available": True},
                ],
            },
        )
        self.assertEqual(v1.status_code, 200)

        # 민수: 1번 가능, 2번 가능
        v2 = self.client.put(
            f"/api/meetings/{self.code}/votes",
            json={
                "participant_token": self.minsu_token,
                "votes": [
                    {"slot_id": slot1_id, "available": True},
                    {"slot_id": slot2_id, "available": True},
                ],
            },
        )
        self.assertEqual(v2.status_code, 200)

        # 정렬 확인: 불가 0명(2번)이 불가 1명(1번)보다 먼저 와야 함
        meeting = self.client.get(f"/api/meetings/{self.code}").get_json()
        slots = meeting["time_slots"]
        self.assertEqual([s["id"] for s in slots], [slot2_id, slot1_id])
        self.assertEqual(slots[0]["unavailable_count"], 0)
        self.assertEqual(slots[0]["available_count"], 2)
        self.assertEqual(slots[1]["unavailable_count"], 1)
        self.assertEqual(slots[1]["unavailable_names"], ["총무"])

        # 총무가 1번을 가능으로 수정하고 2번을 불가로 수정 -> 순서가 뒤집혀야 함
        v3 = self.client.put(
            f"/api/meetings/{self.code}/votes",
            json={
                "participant_token": self.organizer_token,
                "votes": [
                    {"slot_id": slot1_id, "available": True},
                    {"slot_id": slot2_id, "available": False},
                ],
            },
        )
        self.assertEqual(v3.status_code, 200)

        meeting_after = self.client.get(f"/api/meetings/{self.code}").get_json()
        self.assertEqual([s["id"] for s in meeting_after["time_slots"]], [slot1_id, slot2_id])

    def test_confirmed_meeting_blocks_changes(self):
        s1 = self.client.post(
            f"/api/meetings/{self.code}/time-slots",
            json={"participant_token": self.organizer_token, "slot_label": "2026-12-26 18:00"},
        )
        slot1_id = s1.get_json()["id"]

        # DB에 확정 시간 기록
        conn = db._connect()
        try:
            with conn:
                conn.execute(
                    "UPDATE meetings SET confirmed_time = ? WHERE code = ?",
                    ("2026-12-26 18:00", self.code),
                )
        finally:
            conn.close()

        # 확정 후 후보 시간 추가 차단 (409)
        add_after = self.client.post(
            f"/api/meetings/{self.code}/time-slots",
            json={"participant_token": self.organizer_token, "slot_label": "2026-12-28 18:00"},
        )
        self.assertEqual(add_after.status_code, 409)

        # 확정 후 투표 저장/수정 차단 (409)
        vote_after = self.client.put(
            f"/api/meetings/{self.code}/votes",
            json={
                "participant_token": self.minsu_token,
                "votes": [{"slot_id": slot1_id, "available": True}],
            },
        )
        self.assertEqual(vote_after.status_code, 409)

    def test_place_vote_confirm_and_blocks(self):
        # 장소 후보 2개 추가
        p1 = self.client.post(
            f"/api/meetings/{self.code}/places",
            json={"participant_token": self.organizer_token, "place_name": "대연동 OO삼겹살"},
        )
        self.assertEqual(p1.status_code, 201)
        place1_id = p1.get_json()["id"]

        p2 = self.client.post(
            f"/api/meetings/{self.code}/places",
            json={"participant_token": self.minsu_token, "place_name": "경성대 XX카페"},
        )
        self.assertEqual(p2.status_code, 201)
        place2_id = p2.get_json()["id"]

        # 중복 장소 차단 (409)
        dup = self.client.post(
            f"/api/meetings/{self.code}/places",
            json={"participant_token": self.organizer_token, "place_name": "대연동 OO삼겹살"},
        )
        self.assertEqual(dup.status_code, 409)

        # 투표: 1번에 2표, 2번에 1표
        self.assertEqual(
            self.client.put(
                f"/api/meetings/{self.code}/place-votes",
                json={"participant_token": self.organizer_token, "place_id": place1_id, "voted": True},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.put(
                f"/api/meetings/{self.code}/place-votes",
                json={"participant_token": self.minsu_token, "place_id": place1_id, "voted": True},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.put(
                f"/api/meetings/{self.code}/place-votes",
                json={"participant_token": self.minsu_token, "place_id": place2_id, "voted": True},
            ).status_code,
            200,
        )

        # 득표수 많은 순 정렬 확인
        meeting = self.client.get(f"/api/meetings/{self.code}").get_json()
        self.assertEqual([p["id"] for p in meeting["places"]], [place1_id, place2_id])
        self.assertEqual(meeting["places"][0]["vote_count"], 2)

        # 총무 PIN으로 최종 확정
        conf = self.client.post(
            f"/api/meetings/{self.code}/confirm",
            headers={"X-Meeting-Pin": self.pin},
            json={
                "confirmed_time": "2026-12-26 18:00",
                "confirmed_place": "대연동 OO삼겹살",
            },
        )
        self.assertEqual(conf.status_code, 200)
        self.assertEqual(conf.get_json()["confirmed_place"], "대연동 OO삼겹살")

        # 확정 후 시간/장소 추가 및 투표 모두 차단 (409)
        self.assertEqual(
            self.client.post(
                f"/api/meetings/{self.code}/time-slots",
                json={"participant_token": self.organizer_token, "slot_label": "2026-12-28 18:00"},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                f"/api/meetings/{self.code}/places",
                json={"participant_token": self.organizer_token, "place_name": "새 장소"},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.put(
                f"/api/meetings/{self.code}/place-votes",
                json={"participant_token": self.minsu_token, "place_id": place1_id, "voted": False},
            ).status_code,
            409,
        )

    def test_pin_lockout_after_5_failures(self):
        wrong_pin = "0000" if self.pin != "0000" else "9999"
        for i in range(4):
            res = self.client.post(
                f"/api/meetings/{self.code}/confirm",
                headers={"X-Meeting-Pin": wrong_pin},
                json={"confirmed_time": "2026-12-26 18:00", "confirmed_place": "대연동 OO삼겹살"},
            )
            self.assertEqual(res.status_code, 403, f"Attempt {i + 1} should be 403")

        # 5번째 실패 -> 429 차단
        res5 = self.client.post(
            f"/api/meetings/{self.code}/confirm",
            headers={"X-Meeting-Pin": wrong_pin},
            json={"confirmed_time": "2026-12-26 18:00", "confirmed_place": "대연동 OO삼겹살"},
        )
        self.assertEqual(res5.status_code, 429)

        # 잠금 중에는 맞는 PIN을 넣어도 429 차단
        res_correct = self.client.post(
            f"/api/meetings/{self.code}/confirm",
            headers={"X-Meeting-Pin": self.pin},
            json={"confirmed_time": "2026-12-26 18:00", "confirmed_place": "대연동 OO삼겹살"},
        )
        self.assertEqual(res_correct.status_code, 429)

    def test_export_meeting_json_and_guards(self):
        # 확정 전에는 내보내기 차단 (409)
        before = self.client.get(
            f"/api/meetings/{self.code}/export",
            headers={"X-Meeting-Pin": self.pin},
        )
        self.assertEqual(before.status_code, 409)

        # 확정
        conf = self.client.post(
            f"/api/meetings/{self.code}/confirm",
            headers={"X-Meeting-Pin": self.pin},
            json={
                "confirmed_time": "2026-12-26 18:00",
                "confirmed_place": "대연동 OO삼겹살",
            },
        )
        self.assertEqual(conf.status_code, 200)

        # 틀린 PIN -> 403
        wrong_pin = "0000" if self.pin != "0000" else "9999"
        bad = self.client.get(
            f"/api/meetings/{self.code}/export",
            headers={"X-Meeting-Pin": wrong_pin},
        )
        self.assertEqual(bad.status_code, 403)

        # 맞는 PIN -> 200 및 contract/meeting-export.json 형식 확인
        ok = self.client.get(
            f"/api/meetings/{self.code}/export",
            headers={"X-Meeting-Pin": self.pin},
        )
        self.assertEqual(ok.status_code, 200)
        body = ok.get_json()
        self.assertEqual(body["meeting_code"], self.code)
        self.assertEqual(body["title"], "종강 모임")
        self.assertEqual(body["confirmed_time"], "2026-12-26 18:00")
        self.assertEqual(body["confirmed_place"], "대연동 OO삼겹살")
        self.assertEqual(body["organizer"], "총무")
        self.assertEqual(body["participants"], ["총무", "민수"])
        self.assertEqual(body["expenses"], [])
        self.assertEqual(body["member_summary"], [])

    # ---- 총무 전용: 후보 시간·장소 수정과 삭제 ----
    def _add_candidates(self):
        slot = self.client.post(
            f"/api/meetings/{self.code}/time-slots",
            json={"participant_token": self.minsu_token, "slot_label": "2026-12-26 18:00"},
        )
        place = self.client.post(
            f"/api/meetings/{self.code}/places",
            json={"participant_token": self.minsu_token, "place_name": "대연동 OO삼겹살"},
        )
        self.assertEqual(slot.status_code, 201)
        self.assertEqual(place.status_code, 201)
        return slot.get_json()["id"], place.get_json()["id"]

    def _wrong_pin(self):
        return "0000" if self.pin != "0000" else "9999"

    def test_edit_delete_candidates_wrong_pin_403(self):
        slot_id, place_id = self._add_candidates()
        headers = {"X-Meeting-Pin": self._wrong_pin()}
        base = f"/api/meetings/{self.code}"
        calls = [
            self.client.patch(f"{base}/time-slots/{slot_id}", headers=headers, json={"slot_label": "2026-12-27 19:00"}),
            self.client.delete(f"{base}/time-slots/{slot_id}", headers=headers),
            self.client.patch(f"{base}/places/{place_id}", headers=headers, json={"place_name": "다른 식당"}),
            self.client.delete(f"{base}/places/{place_id}", headers=headers),
        ]
        for res in calls:
            self.assertEqual(res.status_code, 403)

        # 후보는 그대로 남아 있다
        meeting = self.client.get(base).get_json()
        self.assertEqual(len(meeting["time_slots"]), 1)
        self.assertEqual(len(meeting["places"]), 1)

    def test_edit_delete_candidates_after_confirm_409(self):
        slot_id, place_id = self._add_candidates()
        base = f"/api/meetings/{self.code}"
        headers = {"X-Meeting-Pin": self.pin}
        conf = self.client.post(
            f"{base}/confirm",
            headers=headers,
            json={"confirmed_time": "2026-12-26 18:00", "confirmed_place": "대연동 OO삼겹살"},
        )
        self.assertEqual(conf.status_code, 200)

        calls = [
            self.client.patch(f"{base}/time-slots/{slot_id}", headers=headers, json={"slot_label": "2026-12-27 19:00"}),
            self.client.delete(f"{base}/time-slots/{slot_id}", headers=headers),
            self.client.patch(f"{base}/places/{place_id}", headers=headers, json={"place_name": "다른 식당"}),
            self.client.delete(f"{base}/places/{place_id}", headers=headers),
        ]
        for res in calls:
            self.assertEqual(res.status_code, 409)

    def test_edit_delete_candidates_success(self):
        slot_id, place_id = self._add_candidates()
        base = f"/api/meetings/{self.code}"
        headers = {"X-Meeting-Pin": self.pin}

        # 투표를 하나 남겨 두고, 삭제하면 투표도 함께 사라지는지 본다
        vote = self.client.put(
            f"{base}/votes",
            json={"participant_token": self.minsu_token, "votes": [{"slot_id": slot_id, "available": True}]},
        )
        self.assertEqual(vote.status_code, 200)
        pv = self.client.put(
            f"{base}/place-votes",
            json={"participant_token": self.minsu_token, "place_id": place_id, "voted": True},
        )
        self.assertEqual(pv.status_code, 200)

        # 수정
        res = self.client.patch(f"{base}/time-slots/{slot_id}", headers=headers, json={"slot_label": "2026-12-27 19:00"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"id": slot_id, "slot_label": "2026-12-27 19:00"})
        res = self.client.patch(f"{base}/places/{place_id}", headers=headers, json={"place_name": "다른 식당"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"id": place_id, "place_name": "다른 식당"})

        meeting = self.client.get(base).get_json()
        self.assertEqual(meeting["time_slots"][0]["slot_label"], "2026-12-27 19:00")
        self.assertEqual(meeting["places"][0]["place_name"], "다른 식당")
        self.assertEqual(meeting["time_slots"][0]["available_names"], ["민수"])

        # 빈 값은 400, 없는 후보는 404
        empty = self.client.patch(f"{base}/places/{place_id}", headers=headers, json={"place_name": "  "})
        self.assertEqual(empty.status_code, 400)
        missing = self.client.delete(f"{base}/time-slots/9999", headers=headers)
        self.assertEqual(missing.status_code, 404)

        # 삭제
        res = self.client.delete(f"{base}/time-slots/{slot_id}", headers=headers)
        self.assertEqual(res.status_code, 200)
        res = self.client.delete(f"{base}/places/{place_id}", headers=headers)
        self.assertEqual(res.status_code, 200)
        meeting = self.client.get(base).get_json()
        self.assertEqual(meeting["time_slots"], [])
        self.assertEqual(meeting["places"], [])


if __name__ == "__main__":
    unittest.main()
