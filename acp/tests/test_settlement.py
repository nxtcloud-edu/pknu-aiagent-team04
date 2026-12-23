"""정산 계산을 확인한다. 값은 ../계획/계획서.md의 "계산 확인표"와 "정산 예시"다.

실행: python -m unittest discover tests
"""

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from features.settlement import EXAMPLE, SettlementError, main, per_person, settle, table, totals  # noqa: E402

NAMES = ["민수", "지연", "영희", "지훈", "총무"]
MEETING = {"meeting_code": "abc123", "title": "종강 모임", "confirmed_time": "2026-12-26 18:00",
           "confirmed_place": "대연동 OO삼겹살", "organizer": "총무", "participants": NAMES}


def expense(total=10000, targets=("민수", "지연", "총무"), item="1차"):
    return {"item": item, "total_amount": total, "targets": list(targets)}


class SettlementTest(unittest.TestCase):
    def test_amounts_in_the_plan(self):
        for total, count, amount in ((120000, 5, 24000), (25000, 4, 6250), (30000, 2, 15000), (10000, 3, 3334)):
            with self.subTest(total=total, count=count):
                self.assertEqual(per_person(total, count), amount)
                result = settle(MEETING, [expense(total, NAMES[:count])])
                self.assertEqual(totals(result)["charged"], amount * count)

    def test_example_meeting_matches_the_contract(self):
        expected = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spoken = [{k: e[k] for k in ("item", "total_amount", "targets")} for e in expected["expenses"]]
        result = settle(MEETING, spoken)
        self.assertEqual(result, expected)
        self.assertEqual(totals(result), {"charged": 175000, "to_collect": 144750})

    def test_amount_written_by_ai_is_ignored(self):
        row = dict(expense(), per_person_amount=1)
        self.assertEqual(settle(MEETING, [row])["expenses"][0]["per_person_amount"], 3334)

    def test_person_who_joined_nothing_owes_nothing(self):
        dues = {m["name"]: m["total_due"] for m in settle(MEETING, [expense()])["member_summary"]}
        self.assertEqual(dues, {"민수": 3334, "지연": 3334, "영희": 0, "지훈": 0, "총무": 3334})

    def test_wrong_expenses_are_refused(self):
        cases = {
            "참여자가 한 명도": [expense(targets=[])],
            "명단에 없는 이름입니다: 철수": [expense(targets=["민수", "철수"])],
            "두 번": [expense(targets=["민수", "민수"])],
            "정수": [expense(total="10,000")],
            "지출이 없습니다": [],
            "사용처": [expense(item=" ")],
        }
        for message, rows in cases.items():
            with self.subTest(message=message), self.assertRaisesRegex(SettlementError, message):
                settle(MEETING, rows)
        for total in (0, -1, 1.5, True):
            with self.subTest(total=total), self.assertRaises(SettlementError):
                settle(MEETING, [expense(total=total)])

    def test_wrong_meetings_are_refused(self):
        for change in ({"participants": []}, {"organizer": "철수"}, {"participants": NAMES + ["민수"]}):
            with self.subTest(change=change), self.assertRaises(SettlementError):
                settle(dict(MEETING, **change), [expense()])

    def test_table_for_the_screen(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)

            def write(name, text):
                (folder / name).write_text(text, encoding="utf-8")
                return table(folder)
            self.assertEqual(table(folder), {"state": "no_meeting"})
            waiting = write("meeting.json", json.dumps(MEETING))
            self.assertEqual((waiting["state"], waiting["organizer"], waiting["participants"]), ("no_expenses", "총무", NAMES))
            ready = write("expenses.json", json.dumps([expense()]))
            self.assertEqual((ready["state"], ready["totals"]["to_collect"]), ("ready", 6668))
            self.assertEqual(ready["settlement"], settle(MEETING, [expense()]))
            example = json.loads(EXAMPLE.read_text(encoding="utf-8"))["expenses"]
            shown = write("expenses.json", json.dumps(example))
            self.assertEqual({m["name"]: m["total_due"] for m in shown["settlement"]["member_summary"]},
                             {"민수": 24000, "지연": 30250, "영희": 45250, "지훈": 45250, "총무": 30250})
            self.assertEqual(shown["totals"], {"charged": 175000, "to_collect": 144750})
            for text, message in ((json.dumps([expense(targets=["철수"])]), "명단에 없는 이름"), ("[", "expenses.json")):
                broken = write("expenses.json", text)
                self.assertEqual(broken["state"], "error")
                self.assertIn(message, broken["message"])
                self.assertNotIn("settlement", broken)

    def run_main(self, **files):
        """임시 폴더에 파일을 두고 실행한다. 종료 코드와 출력한 글을 돌려준다."""
        with tempfile.TemporaryDirectory() as folder:
            for name, value in files.items():
                text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                (pathlib.Path(folder) / f"{name}.json").write_text(text, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(pathlib.Path(folder))
        return code, out.getvalue()

    def test_command_uses_both_files(self):
        code, text = self.run_main(meeting=MEETING, expenses=[expense()])
        self.assertEqual(code, 0)
        self.assertIn("합계 10,002원, 총무가 받을 돈 6,668원", text)
        self.assertNotIn("예시", text)

    def test_command_without_files_says_it_is_an_example(self):
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("실제 정산이 아닙니다", text)
        self.assertIn("합계 175,000원", text)

    def test_command_with_one_file_names_the_missing_one(self):
        for files, missing in (({"meeting": MEETING}, "expenses.json"), ({"expenses": [expense()]}, "meeting.json")):
            with self.subTest(missing=missing):
                code, text = self.run_main(**files)
                self.assertEqual(code, 1)
                self.assertIn(f"{missing} 파일이 없습니다", text)
                self.assertNotIn("합계", text)

    def test_command_fails_on_bad_files(self):
        for expenses in ("{", [], [expense(targets=["철수"])]):
            with self.subTest(expenses=expenses):
                code, text = self.run_main(meeting=MEETING, expenses=expenses)
                self.assertEqual(code, 1)
                self.assertIn("계산하지 못했습니다", text)
                self.assertNotIn("합계", text)


if __name__ == "__main__":
    unittest.main()
