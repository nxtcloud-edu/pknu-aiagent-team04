"""가짜 웹 서버로 모임 불러오기와 정산 보내기를 확인한다. 실제 웹 서버와 엔진을 부르지 않는다.

실행: python -m unittest discover tests
"""

import contextlib
import io
import json
import pathlib
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import dashboard  # noqa: E402
from features import settlement, web_link  # noqa: E402

PIN = "7391"
MEETING = {"meeting_code": "abc123", "title": "종강 모임", "confirmed_time": "2026-12-26 18:00",
           "confirmed_place": "대연동 OO삼겹살", "organizer": "총무", "participants": ["민수", "지연", "총무"],
           "expenses": [], "member_summary": []}
EXPENSES = [{"item": "1차", "total_amount": 30000, "targets": ["민수", "지연", "총무"]}]


class FakeWeb(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.sent.append((self.path, self.headers.get("X-Meeting-Pin"), raw))
        self.reply()

    def do_GET(self):
        self.server.seen.append((self.path, self.headers.get("X-Meeting-Pin")))
        self.reply()

    def reply(self):
        status, body, headers = self.server.answer
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class WebLinkTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.web = self.serve(HTTPServer(("127.0.0.1", 0), FakeWeb))
        self.web.seen, self.web.sent = [], []
        self.web_answers(200, MEETING)
        self.use_api(f"http://127.0.0.1:{self.web.server_address[1]}")
        self.platform = dashboard.Platform(self.root, status_checker=lambda name: True,
                                           install_checker=lambda engine: True)
        self.app = self.serve(dashboard.serve(self.platform, port=0))

    def serve(self, server):
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def use_api(self, url):
        patch = mock.patch.dict("os.environ", {"NICE_MEET_API": url})
        patch.start()
        self.addCleanup(patch.stop)

    def web_answers(self, status, body, **headers):
        self.web.answer = (status, body, headers)

    def load(self, code="abc123", pin=PIN, **extra):
        return self.post("meeting", {"code": code, "pin": pin, **extra})

    def send(self, checked, pin=PIN):
        return self.post("settlement/send", {"pin": pin, "settlement": checked})

    def ready(self):
        """정산표가 나온 상태를 만들고, 확인 카드에 보일 정산을 돌려준다."""
        self.write("meeting.json", MEETING)
        self.write("expenses.json", EXPENSES)
        result = settlement.table(self.workspace)["settlement"]
        self.web_answers(200, result)
        return result

    def post(self, path, body):
        request = urllib.request.Request(f"http://127.0.0.1:{self.app.server_address[1]}/api/{path}", method="POST",
                                         data=json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def write(self, name, value):
        (self.workspace / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def read(self, name):
        return json.loads((self.workspace / name).read_text(encoding="utf-8"))

    def files(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_confirmed_meeting_is_saved_and_the_pin_is_left_nowhere(self):
        self.web_answers(200, {**MEETING, "pin": PIN, "bank_account": "3333"})   # 약속에 없는 칸은 버린다
        status, body = self.load()
        self.assertEqual((status, body["state"], body["changed"], body["archived"]), (200, "loaded", False, None))
        self.assertEqual(self.read("meeting.json"), MEETING)
        self.assertEqual(self.web.seen, [("/api/meetings/abc123/export", PIN)])
        self.platform.conversation()
        self.assertNotIn(PIN.encode(), b"".join(self.files().values()))
        self.assertNotIn(PIN, json.dumps([body, self.platform.log.events], ensure_ascii=False))

    def test_errors_of_the_web_are_shown_and_nothing_changes(self):
        self.write("meeting.json", MEETING)
        self.write("expenses.json", EXPENSES)
        before = self.files()
        for status in (403, 404, 409, 429):
            with self.subTest(status=status):
                self.web_answers(status, {"error": f"까닭 {PIN}"})
                self.assertEqual(self.load(), (status, {"error": "까닭 ****"}))
        broken = [(500, {"error": "내부"}), (200, b"<html>"), (200, []), (200, {**MEETING, "meeting_code": "zzz999"}),
                  (200, {**MEETING, "participants": []}), (200, {**MEETING, "organizer": "철수"}),
                  (200, {**MEETING, "confirmed_time": None}), (200, b" " * (web_link.MAX_BYTES + 1))]
        for answer in broken:
            with self.subTest(answer=str(answer)[:60]):
                self.web_answers(*answer)
                self.assertEqual(self.load()[0], 502)
        self.assertEqual(self.files(), before)

    def test_redirect_is_not_followed(self):
        self.web_answers(302, {}, Location=f"http://127.0.0.1:{self.web.server_address[1]}/other")
        self.assertEqual(self.load()[0], 502)
        self.assertEqual(len(self.web.seen), 1)

    def test_wrong_input_is_refused_before_asking_the_web(self):
        for code, pin in (("", PIN), ("../x", PIN), ("모임", PIN), ("abc123", "12"), ("abc123", "12a4"), (None, None)):
            self.assertEqual(self.load(code, pin)[0], 400)
        self.use_api("file:///etc")
        self.assertEqual(self.load()[0], 500)
        self.assertEqual(self.web.seen, [])

    def test_web_server_that_is_off(self):
        with socket.socket() as free:   # 아무도 듣지 않는 포트
            free.bind(("127.0.0.1", 0))
            self.use_api(f"http://127.0.0.1:{free.getsockname()[1]}")
            status, body = self.load()
        self.assertEqual(status, 502)
        self.assertIn("켜져 있는지", body["error"])

    def test_same_meeting_keeps_the_expenses_and_the_conversation(self):
        self.write("meeting.json", MEETING)
        self.write("expenses.json", EXPENSES)
        talk = self.platform.conversation()["id"]
        self.platform.store.append(talk, {"role": "user", "text": "안녕"})
        self.web_answers(200, {**MEETING, "participants": ["민수", "지연", "총무", "영희"]})
        self.assertEqual(self.load()[1]["changed"], False)
        self.assertEqual((self.read("expenses.json"), len(self.read("meeting.json")["participants"])), (EXPENSES, 4))
        self.assertEqual(self.platform.conversation()["id"], talk)

    def test_other_meeting_is_confirmed_then_the_old_expenses_are_kept_aside(self):
        old = {**MEETING, "meeting_code": "old999", "title": "앞 모임"}
        self.write("meeting.json", old)
        self.write("expenses.json", EXPENSES)
        self.platform.make_notice()
        talk = self.platform.conversation()["id"]
        self.platform.store.append(talk, {"role": "user", "text": "앞 모임 이야기"})
        before = self.files()
        status, body = self.load()
        self.assertEqual((status, body), (200, {"state": "confirm", "title": "종강 모임", "current": "앞 모임", "expenses": True}))
        self.assertEqual(self.files(), before)

        body = self.load(replace=True)[1]
        self.assertTrue(body["archived"].startswith("이전모임-old999-"))
        self.assertEqual(self.read(f"{body['archived']}/expenses.json"), EXPENSES)
        self.assertEqual(self.read(f"{body['archived']}/meeting.json"), old)
        self.assertEqual(self.read("meeting.json"), MEETING)
        self.assertFalse((self.workspace / "expenses.json").exists())
        self.assertFalse((self.workspace / "notice.html").exists())
        self.assertEqual(self.platform.conversation()["messages"], [])   # 엔진이 앞 모임의 명단을 기억하지 않는다
        self.assertTrue((self.root / "conversations" / f"{talk}.json").is_file())

    def test_old_expenses_return_when_the_meeting_cannot_be_saved(self):
        self.write("meeting.json", {**MEETING, "meeting_code": "old999"})
        self.write("expenses.json", EXPENSES)
        real = pathlib.Path.replace

        def fail_on_meeting(path, target):
            if pathlib.Path(target).name == "meeting.json":
                raise PermissionError("잠겨 있음")
            return real(path, target)
        with mock.patch.object(pathlib.Path, "replace", fail_on_meeting):
            self.assertEqual(self.load(replace=True)[0], 500)
        self.assertEqual((self.read("meeting.json")["meeting_code"], self.read("expenses.json")), ("old999", EXPENSES))
        self.assertFalse((self.workspace / "meeting.json.tmp").exists())

    def test_meeting_is_loaded_even_when_the_notice_cannot_be_changed(self):
        self.write("meeting.json", {**MEETING, "meeting_code": "old999"})
        self.write("expenses.json", EXPENSES)
        (self.workspace / "notice.html").mkdir()   # 지울 수 없는 공지문
        talk = self.platform.conversation()["id"]
        self.platform.store.append(talk, {"role": "user", "text": "앞 모임 이야기"})
        with contextlib.redirect_stderr(io.StringIO()) as log:
            status, body = self.load(replace=True)
        self.assertEqual((status, body["state"], body["changed"]), (200, "loaded", True))
        self.assertIn("공지문", log.getvalue())
        self.assertEqual(self.read(f"{body['archived']}/expenses.json"), EXPENSES)
        self.assertEqual(self.read("meeting.json"), MEETING)
        self.assertEqual(self.platform.conversation()["messages"], [])

    def test_busy_engine_refuses_loading(self):
        self.platform.state = "busy"
        self.assertEqual(self.load()[0], 409)
        self.assertEqual(self.web.seen, [])

    # ---- 정산 보내기 ----

    def test_settlement_is_sent_in_the_agreed_shape_without_the_pin(self):
        result, before = self.ready(), self.files()
        self.assertEqual(self.send(result), (200, {"state": "sent", "title": "종강 모임"}))
        (path, pin, raw), = self.web.sent
        self.assertEqual((path, pin), ("/api/meetings/abc123/settlement", PIN))
        self.assertNotIn(PIN.encode(), raw)
        example = json.loads((dashboard.ROOT.parent / "contract" / "settlement.json").read_text(encoding="utf-8"))
        body = json.loads(raw)
        self.assertEqual(body, result)
        self.assertEqual(body.keys(), example.keys())
        self.assertEqual(self.files(), before)
        self.assertNotIn(PIN, json.dumps(self.platform.log.events, ensure_ascii=False))

    def test_changed_settlement_is_not_sent(self):
        old = self.ready()
        self.write("expenses.json", [{**EXPENSES[0], "total_amount": 60000}])
        for checked in (old, None, {}):
            status, body = self.send(checked)
            self.assertEqual(status, 409)
            self.assertIn("바뀌어서", body["error"])
        self.assertEqual(self.web.sent, [])

    def test_nothing_to_send(self):
        self.assertEqual(self.send(None)[0], 409)
        self.write("meeting.json", MEETING)
        self.assertIn("지출이 없습니다", self.send(None)[1]["error"])
        self.write("expenses.json", [{**EXPENSES[0], "targets": ["철수"]}])
        self.assertIn("철수", self.send(None)[1]["error"])
        self.assertEqual(self.web.sent, [])

    def test_errors_of_the_web_are_shown_when_sending(self):
        result = self.ready()
        for status in (400, 403, 404, 429):
            with self.subTest(status=status):
                self.web_answers(status, {"error": f"까닭 {PIN}"})
                self.assertEqual(self.send(result), (status, {"error": "까닭 ****"}))
        other = {**result, "member_summary": [{**m, "total_due": 1} for m in result["member_summary"]]}
        for answer in ((500, {}), (200, b"<html>"), (200, {}), (200, []), (200, other)):   # other: 웹에 다른 금액이 저장됐다
            with self.subTest(answer=str(answer)[:60]):
                self.web_answers(*answer)
                self.assertEqual(self.send(result)[0], 502)

    def test_sending_does_not_follow_a_redirect(self):
        result = self.ready()
        self.web_answers(302, {}, Location=f"http://127.0.0.1:{self.web.server_address[1]}/other")
        self.assertEqual(self.send(result)[0], 502)
        self.assertEqual((len(self.web.sent), self.web.seen), (1, []))

    def test_sending_needs_a_pin_a_web_server_and_a_free_engine(self):
        result = self.ready()
        for pin in (None, "", "12", "12a4"):
            self.assertEqual(self.send(result, pin)[0], 400)
        self.platform.state = "busy"
        self.assertEqual(self.send(result)[0], 409)
        self.platform.state = "idle"
        self.assertEqual(self.web.sent, [])
        with socket.socket() as free:   # 아무도 듣지 않는 포트
            free.bind(("127.0.0.1", 0))
            self.use_api(f"http://127.0.0.1:{free.getsockname()[1]}")
            status, body = self.send(result)
        self.assertEqual(status, 502)
        self.assertIn("켜져 있는지", body["error"])


if __name__ == "__main__":
    unittest.main()
