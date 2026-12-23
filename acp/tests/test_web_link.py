"""가짜 웹 서버로 모임 불러오기, 정산 보내기, 입금 상태 바꾸기, 계좌번호 저장하기를 확인한다. 실제 웹 서버와 엔진을 부르지 않는다.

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
from features import account, payments, settlement, web_link  # noqa: E402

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

    def do_PATCH(self):
        """입금 상태나 계좌번호를 바꾼다. server.patch가 있으면 그 이름에서 그 답을 돌려준다."""
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.sent.append((self.path, self.headers.get("X-Meeting-Pin"), raw))
        change = json.loads(raw)
        self.server.answer = self.server.patch.get(change.get("name")) or (200, {"member_summary": [change], **change}, {})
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
        self.web.seen, self.web.sent, self.web.patch = [], [], {}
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

    def ask_payments(self, *changes):
        """엔진이 payments.json을 쓴 상태를 만들고, 확인 카드에 보일 내용을 돌려준다."""
        self.write("meeting.json", MEETING)
        self.write("payments.json", [{"name": name, "paid": paid} for name, paid in changes])
        return payments.pending(self.workspace)

    def change(self, checked, pin=PIN):
        return self.post("payments", {"pin": pin, "checked": checked})

    def post(self, path, body, method="POST"):
        request = urllib.request.Request(f"http://127.0.0.1:{self.app.server_address[1]}/api/{path}", method=method,
                                         data=None if body is None else json.dumps(body).encode())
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

    # ---- 입금 상태 바꾸기 ----

    def test_payments_are_changed_one_by_one_after_the_check(self):
        checked = self.ask_payments(("민수", True), ("지연", False))
        self.assertEqual((checked["state"], checked["title"]), ("ready", "종강 모임"))
        self.assertEqual(self.web.sent, [])   # 확인하기 전에는 보내지 않는다
        self.assertEqual(self.change(checked), (200, {"state": "changed", "changes": checked["changes"]}))
        self.assertEqual({(path, pin) for path, pin, _ in self.web.sent}, {("/api/meetings/abc123/payments", PIN)})
        self.assertEqual([json.loads(raw) for _, _, raw in self.web.sent],
                         [{"name": "민수", "paid": True}, {"name": "지연", "paid": False}])
        self.assertFalse((self.workspace / "payments.json").exists())
        note = self.platform.conversation()["messages"][-1]
        self.assertEqual((note["role"], "민수 입금 완료, 지연 미입금" in note["text"]), ("note", True))
        self.assertNotIn(PIN.encode(), b"".join(self.files().values()))
        self.assertNotIn(PIN, json.dumps(self.platform.log.events, ensure_ascii=False))

    def test_wrong_payments_are_explained_and_not_sent(self):
        self.assertEqual(payments.pending(self.workspace), {"state": "none"})
        self.write("payments.json", [{"name": "민수", "paid": True}])
        self.assertIn("모임 정보", payments.pending(self.workspace)["message"])
        wrong = {"철수": [{"name": "철수", "paid": True}], "총무 본인": [{"name": "총무", "paid": True}],
                 "두 번": [{"name": "민수", "paid": True}, {"name": "민수", "paid": False}],
                 "알 수 없습니다": [{"name": "민수", "paid": "완료"}], "모양": {"name": "민수"}, "명단에 없는": [{"paid": True}]}
        self.write("meeting.json", MEETING)
        for reason, value in wrong.items():
            with self.subTest(reason=reason):
                self.write("payments.json", value)
                data = payments.pending(self.workspace)
                self.assertEqual(data["state"], "error")
                self.assertIn(reason, data["message"])
                self.assertEqual(self.change(data)[0], 409)
        (self.workspace / "payments.json").write_text("{", encoding="utf-8")
        self.assertEqual(payments.pending(self.workspace)["state"], "error")
        self.write("payments.json", [])
        self.assertEqual(self.change(None)[0], 409)
        self.assertEqual(self.web.sent, [])

    def test_payments_changed_after_the_check_are_not_sent(self):
        old = self.ask_payments(("민수", True))
        self.ask_payments(("지연", True))
        self.assertEqual(self.change(old)[0], 409)
        self.platform.state = "busy"
        self.assertEqual(self.change(payments.pending(self.workspace))[0], 409)
        self.assertEqual(self.post("payments", None, "DELETE")[0], 409)
        self.assertEqual(self.web.sent, [])
        self.assertTrue((self.workspace / "payments.json").exists())

    def test_only_the_people_who_failed_stay(self):
        checked = self.ask_payments(("민수", True), ("지연", True))
        self.web.patch = {"지연": (400, {"error": "정산 대상에 없는 이름입니다: 지연"}, {})}
        status, body = self.change(checked)
        self.assertEqual(status, 400)
        self.assertIn("바꿨습니다: 민수 입금 완료. 바꾸지 못했습니다: 지연.", body["error"])
        self.assertEqual(self.read("payments.json"), [{"name": "지연", "paid": True}])
        self.web.patch = {}
        self.assertEqual(self.change(payments.pending(self.workspace))[0], 200)
        self.assertEqual(len(self.web.sent), 3)   # 민수는 다시 보내지 않는다

    def test_errors_of_the_web_are_shown_and_the_request_stays(self):
        checked = self.ask_payments(("민수", True))
        same = {"member_summary": [{"name": "민수", "paid": False}]}   # 답은 왔지만 바뀌지 않았다
        for answer, status, word in (((403, {"error": f"틀림 {PIN}"}, {}), 403, "틀림 ****"),
                                     ((429, {"error": "막힘"}, {}), 429, "막힘"),
                                     ((404, {"error": "아직 등록된 정산이 없습니다."}, {}), 404, "nice_meet 웹으로 보내기"),
                                     ((404, {"error": "없는 모임입니다."}, {}), 404, "없는 모임"),
                                     ((404, b"<html>", {}), 502, "기능이 아직 없습니다"),
                                     ((405, b"<html>", {}), 502, "기능이 아직 없습니다"),
                                     ((302, {}, {"Location": "/other"}), 502, "다른 주소"),
                                     ((200, same, {}), 502, "확인하지 못했습니다"), ((200, [], {}), 502, "확인하지 못했습니다")):
            with self.subTest(answer=str(answer)[:60]):
                self.web.patch = {"민수": answer}
                got, body = self.change(checked)
                self.assertEqual(got, status)
                self.assertIn(word, body["error"])
        self.assertEqual(self.change(checked, "12")[0], 400)
        self.assertEqual(payments.pending(self.workspace), checked)
        self.assertEqual(self.web.seen, [])

    def test_payments_can_be_cancelled_and_do_not_move_to_another_meeting(self):
        self.ask_payments(("민수", True))
        self.assertEqual(self.post("payments", None, "DELETE"), (200, {"state": "none"}))
        self.assertFalse((self.workspace / "payments.json").exists())
        self.ask_payments(("민수", True))
        self.load()   # 같은 모임을 다시 불러오면 남는다
        self.assertEqual(payments.pending(self.workspace)["state"], "ready")
        self.web_answers(200, {**MEETING, "meeting_code": "new777"})
        self.assertEqual(self.load("new777", replace=True)[0], 200)
        self.assertEqual(payments.pending(self.workspace), {"state": "none"})
        self.assertEqual(self.web.sent, [])

    # ---- 채팅으로 총무 계좌번호 저장하기 ----

    def save_account(self, pin=PIN, value="카카오뱅크 3333-01-1234567", code="abc123"):
        return self.post("account", {"pin": pin, "account": value, "meeting_code": code})

    def test_account_words_are_found_and_other_words_go_to_the_engine(self):
        for text, expected in (
                ("계좌 카카오뱅크 3333-01-1234567", "카카오뱅크 3333-01-1234567"),
                ("내 계좌는 신한 110 123 456789 야", "신한 110 123 456789"),
                ("3333011234567 카카오뱅크로 보내라고 해줘", "카카오뱅크 3333011234567"),
                ("계좌번호 3333-01-1234567", "3333-01-1234567"),
                ("3333-01-1234567", "3333-01-1234567"),
                ("1차 치킨 45,000원 전원. 계좌는 국민은행 123456-01-123456", "국민은행 123456-01-123456"),
                ("계좌 등록할게", ""), ("계좌번호 좀 바꿔줘", ""), ("총무 계좌를 추가하고 싶어", ""),
                ("계좌번호 설정할래", ""), ("내 계좌 새로 올릴게", ""), ("통장 등록할게", ""), ("등록할래 계좌", ""), ("계좌번호", ""),
                ("계좌 설정", ""), ("계좌 새로 정할래", ""), ("입금 계좌 다시 입력할게", ""), ("통장 번호 알려 줄게", ""),
                ("바꿀 계좌 있어", ""), ("통장 3333-01-1234567", "3333-01-1234567")):
            with self.subTest(text=text):
                self.assertEqual(account.find(text), expected)
        for text in ("1차 치킨 45,000원 전원", "지연 입금 완료", "지연이 계좌로 18334원 보냈어", "우리 하나 더 갔어 20000원",
                     "2026-12-28 18:30에 지연이 계좌로 입금했어", "공연장 대관 100000000원", "총 100,000,000원을 계좌로 받았어",
                     "계좌이체로 치킨 45,000원 전원", "민지가 통장에 넣었어", "계좌번호 뭐야?", "카페 10,000원 추가해줘",
                     "계좌로 보내면 돼?", "계좌 알려줘", "통장에 돈이 없어"):
            with self.subTest(text=text):
                self.assertIsNone(account.find(text))

    def test_account_is_not_sent_to_the_engine_and_is_saved_after_the_check(self):
        self.write("meeting.json", MEETING)
        with mock.patch.object(self.platform, "prompt") as prompt:
            status, card = self.post("prompt", {"text": "계좌 카카오뱅크 3333-01-1234567"})
        prompt.assert_not_called()
        self.assertEqual((status, card), (200, {"state": "account", "account": "카카오뱅크 3333-01-1234567",
                                                "title": "종강 모임", "meeting_code": "abc123"}))
        self.assertEqual(self.web.sent, [])   # 누르기 전에는 웹이 바뀌지 않는다
        self.assertEqual(self.save_account(), (200, {"state": "saved"}))
        [(path, pin, raw)] = self.web.sent
        self.assertEqual((path, pin), ("/api/meetings/abc123/bank-account", PIN))
        self.assertEqual(json.loads(raw), {"bank_account": "카카오뱅크 3333-01-1234567"})
        left = json.dumps(self.platform.log.events, ensure_ascii=False).encode() + b"".join(self.files().values())
        self.assertIn("입금 계좌를 저장했습니다".encode(), left)
        for secret in (b"1234567", PIN.encode()):
            self.assertNotIn(secret, left)

    def test_account_problems_are_explained(self):
        status, body = self.post("prompt", {"text": "계좌 등록할게"})
        self.assertEqual(status, 409)
        self.assertIn("모임을 불러온", body["error"])
        self.write("meeting.json", MEETING)
        self.assertEqual(self.save_account(code="new777")[0], 409)
        for value in ("", "  ", None, "카카오뱅크", "1" * 101):
            with self.subTest(value=value):
                self.assertEqual(self.save_account(value=value)[0], 400)
        self.assertEqual(self.save_account(pin="12")[0], 400)
        self.assertEqual(self.web.sent, [])
        for answer, status, words in (((403, {"error": "PIN이 맞지 않습니다."}, {}), 403, "PIN이 맞지"),
                                      ((404, b"<html>", {}), 502, "최신 코드"),
                                      ((200, {"bank_account": "다른 번호"}, {}), 502, "확인하지 못했습니다"),
                                      ((200, [], {}), 502, "확인하지 못했습니다")):
            with self.subTest(words=words):
                self.web.patch = {None: answer}
                code, body = self.save_account()
                self.assertEqual(code, status)
                self.assertIn(words, body["error"])
        self.use_api("http://127.0.0.1:1")
        self.assertIn("연결하지 못했습니다", self.save_account()[1]["error"])


if __name__ == "__main__":
    unittest.main()
