"""공지문의 금액이 정산표와 같은지 확인한다.

실행: python -m unittest discover tests
"""

import json
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from features import notice, settlement  # noqa: E402


class NoticeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = pathlib.Path(folder.name)
        self.file = self.workspace / "notice.html"
        example = json.loads(settlement.EXAMPLE.read_text(encoding="utf-8"))
        self.write("meeting.json", example)
        self.write("expenses.json", example["expenses"])

    def write(self, name, value):
        (self.workspace / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def test_amounts_match_the_settlement_table(self):
        made = notice.save(self.workspace)
        data = settlement.table(self.workspace)
        self.assertEqual(self.file.read_text(encoding="utf-8"), made["html"])
        for m in data["settlement"]["member_summary"]:
            due = f"{m['total_due']:,}원"
            if m["name"] == data["settlement"]["organizer"]:
                self.assertNotIn(f"- {m['name']} {due}", made["text"])
            else:
                self.assertIn(f"- {m['name']} {due}\n", made["text"])
                self.assertIn(f"<td>{m['name']}</td><td>{due}</td>", made["html"])
        for e in data["settlement"]["expenses"]:
            self.assertIn(f"- {e['item']} {e['total_amount']:,}원 ({len(e['targets'])}명, 1인당 {e['per_person_amount']:,}원)",
                          made["text"])
        # 두 글에 나오는 금액은 정산표에 있는 금액뿐이다
        known = {data["totals"]["charged"]} | {m["total_due"] for m in data["settlement"]["member_summary"]}
        known |= {e[k] for e in data["settlement"]["expenses"] for k in ("total_amount", "per_person_amount")}
        for written in (made["text"], made["html"]):
            self.assertLessEqual({int(n.replace(",", "")) for n in re.findall(r"([\d,]+)원", written) if n != "1"}, known)

    def test_rounding_and_people_who_owe_nothing(self):
        self.assertNotIn("올려서", notice.save(self.workspace)["text"])
        self.write("expenses.json", [{"item": "1차", "total_amount": 10000, "targets": ["민수", "지연", "총무"]}])
        text = notice.save(self.workspace)["text"]
        self.assertIn("\n낼 돈 합계 10,002원\n", text)
        self.assertIn("<td>낼 돈 합계</td><td>10,002원</td>", self.file.read_text(encoding="utf-8"))
        self.assertIn("올려서", text)
        self.assertNotIn("영희", text)

    def test_names_cannot_become_tags(self):
        self.write("expenses.json", [{"item": "<script>x</script>", "total_amount": 1000, "targets": ["민수"]}])
        html = notice.save(self.workspace)["html"]
        self.assertNotIn("<script", html)
        self.assertIn("&lt;script&gt;", html)

    def test_old_notice_is_removed_when_there_is_no_settlement(self):
        notice.save(self.workspace)
        self.write("expenses.json", [])
        self.assertEqual(notice.save(self.workspace), {"state": "no_expenses"})
        self.assertFalse(self.file.exists())
        self.write("expenses.json", [{"item": "1차", "total_amount": 1000, "targets": ["철수"]}])
        broken = notice.save(self.workspace)
        self.assertEqual(broken["state"], "error")
        self.assertIn("철수", broken["message"])


if __name__ == "__main__":
    unittest.main()
