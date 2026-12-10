"""Buffered HTTP transport for the workbench's interactive operations."""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

from ..records.contracts import Conflict, NotFound
from ._payload import decode_body, parse_target, require_object
from .contracts import Reply, operation_index


def routes(operations):
    return {"routes": [op.describe() for op in operations]}


def dispatch(application, method, target, data=None):
    try:
        path, query = parse_target(target)
        if method == "GET" and path == "/healthz":
            return Reply(HTTPStatus.OK, {"status": "ok", "service": application.name})
        if method == "GET" and path == "/routes":
            return Reply(HTTPStatus.OK, routes(application.operations))
        operation = operation_index(application.operations).get(path)
        if operation is None:
            return Reply.error(HTTPStatus.NOT_FOUND, f"unknown resource {path}")
        if method == "OPTIONS":
            return Reply(HTTPStatus.OK, {"allows": [operation.method, "OPTIONS"], "path": path})
        if operation.method != method:
            return Reply.error(HTTPStatus.METHOD_NOT_ALLOWED, f"{path} uses {operation.method}")
        if method == "POST" and query:
            raise ValueError("send POST fields in the JSON body")
        payload = require_object(data) if method == "POST" else query
        return Reply(HTTPStatus.OK, application.run(operation.name, payload))
    except NotFound as error:
        return Reply.error(HTTPStatus.NOT_FOUND, str(error))
    except Conflict as error:
        return Reply.error(HTTPStatus.CONFLICT, str(error))
    except (ValueError, TypeError) as error:
        return Reply.error(HTTPStatus.BAD_REQUEST, str(error))


def handler_for(application):
    class Handler(BaseHTTPRequestHandler):
        def write_reply(self, reply):
            body = json.dumps(reply.value, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(reply.status)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def fixed_status(self, status, message):
            self.close_connection = True
            self.write_reply(Reply.error(status, message))

        def do_OPTIONS(self):
            self.write_reply(dispatch(application, "OPTIONS", self.path))

        def do_HEAD(self):
            response = dispatch(application, "GET", self.path)
            data = json.dumps(response.value, ensure_ascii=False).encode("utf-8")
            self.send_response(response.status)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()

        def do_GET(self):
            self.write_reply(dispatch(application, "GET", self.path))

        def do_POST(self):
            try:
                data = decode_body(self.headers, self.rfile)
            except OverflowError as error:
                self.fixed_status(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, str(error))
                return
            except ValueError as error:
                self.fixed_status(HTTPStatus.BAD_REQUEST, str(error))
                return
            self.write_reply(dispatch(application, "POST", self.path, data))

    return Handler


def serve(application, host, port):
    with ThreadingHTTPServer((host, port), handler_for(application)) as server:
        server.serve_forever()



def describe_operation(application, name):
    for operation in application.operations:
        if operation.name == name:
            return operation.describe()
    raise NotFound(f"unknown operation {name}")
