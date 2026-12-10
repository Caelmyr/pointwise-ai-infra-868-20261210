from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from calltrace.product import Application
from calltrace.workbench.service import dispatch
from calltrace.workbench._payload import decode_body, parse_target


class TestHTTP(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "service.sqlite"
        self.app = Application(self.path)

    def test_health_does_not_touch_storage(self):
        reply = dispatch(self.app, "GET", "/healthz")
        self.assertEqual(reply.status, 200)
        self.assertEqual(reply.value, {"status": "ok", "service": self.app.name})
        self.assertFalse(self.path.exists())

    def test_route_list_reflects_real_operation_methods(self):
        reply = dispatch(self.app, "GET", "/routes")
        self.assertEqual(reply.status, 200)
        self.assertEqual(len(reply.value["routes"]), len(self.app.operations))
        for operation in self.app.operations:
            with self.subTest(path=operation.path):
                self.assertIn(operation.describe(), reply.value["routes"])
                options = dispatch(self.app, "OPTIONS", operation.path)
                self.assertEqual(options.value["allows"], [operation.method, "OPTIONS"])

    def test_known_operation_with_wrong_method(self):
        chosen = self.app.operations[0]
        wrong = "POST" if chosen.method == "GET" else "GET"
        reply = dispatch(self.app, wrong, chosen.path)
        self.assertEqual(reply.status, 405)
        self.assertIn(chosen.method, reply.value["error"])
        self.assertFalse(self.path.exists())

    def test_duplicate_query_does_not_last_write_win(self):
        with self.assertRaisesRegex(ValueError, "multiple times"):
            parse_target("/api/sample?record=first&record=second")
        reply = dispatch(self.app, "GET", "/routes?record=first&record=second")
        self.assertEqual(reply.status, 400)
        self.assertIn("record", reply.value["error"])

    def test_decodes_utf8_json_body_with_exact_length(self):
        body = '{"location":"西区"}'.encode()
        headers = Message()
        headers["Content-Type"] = "application/json; charset=utf-8"
        headers["Content-Length"] = str(len(body))
        stream = BytesIO(body + b"tail")
        result = decode_body(headers, stream)
        self.assertEqual(result, {"location": "西区"})
        self.assertEqual(stream.read(), b"tail")

    def test_truncated_body_rejected_before_json_decode(self):
        headers = Message()
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = "14"
        with self.assertRaisesRegex(ValueError, "ended before"):
            decode_body(headers, BytesIO(b'{"a":1}'))

    def test_multiple_content_lengths_rejected(self):
        headers = Message()
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = "2"
        headers["Content-Length"] = "4"
        with self.assertRaisesRegex(ValueError, "one Content-Length"):
            decode_body(headers, BytesIO(b'{}'))

    def test_nonobject_body_is_rejected_without_state(self):
        operation = next(op for op in self.app.operations if op.method == "POST")
        response = dispatch(self.app, "POST", operation.path, [1, 2])
        self.assertEqual(response.status, 400)
        self.assertIn("object", response.value["error"])
        self.assertFalse(self.path.exists())
