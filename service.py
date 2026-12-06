import json
import sqlite3
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen


class Problem(Exception):
    def __init__(self, status, code, **details):
        super().__init__(code)
        self.status = status
        self.body = {'error': code, **details}


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise Problem(400, 'invalid_field', field=field)
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise Problem(400, 'invalid_field', field=field) from None
    return value


def text_list(value, field):
    if not isinstance(value, list) or not value:
        raise Problem(400, 'invalid_field', field=field)
    return tuple(sorted({required_text(item, field) for item in value}))


def query_value(query, field):
    values = query.get(field, [])
    return required_text(values[0] if len(values) == 1 else None, field)


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


@contextmanager
def database(path, *, factory=sqlite3.Connection):
    with closing(sqlite3.connect(path, isolation_level=None, timeout=5, factory=factory)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        yield db


@contextmanager
def write(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def endpoint(path, **query):
    if not query:
        return path
    return f'{path}?{urlencode(query)}'


def json_request(base, method, path, body=None, *, token=None, timeout=5):
    headers = {'Accept': 'application/json'}
    data = None
    if body is not None:
        data = json_text(body).encode('utf-8')
        headers['Content-Type'] = 'application/json; charset=utf-8'
    if token is not None:
        headers['X-Exhibit-Link'] = token
    request = Request(base + path, data=data, headers=headers, method=method)
    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def validate_link_token(token):
    if not token or any(not 33 <= ord(character) <= 126 for character in token):
        raise ValueError('link token must be nonempty printable ASCII without spaces')
    return token


class JsonHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        self.handle_json('GET')

    def do_POST(self):
        self.handle_json('POST')

    def read_body(self):
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            raise Problem(400, 'invalid_content_length') from None
        if length < 1:
            raise Problem(400, 'invalid_content_length')
        if length > 1_048_576:
            raise Problem(413, 'request_too_large')
        try:
            body = json.loads(self.rfile.read(length).decode('utf-8'))
        except (UnicodeError, ValueError, RecursionError):
            raise Problem(400, 'invalid_json') from None
        if not isinstance(body, dict):
            raise Problem(400, 'invalid_json_object')
        return body

    def handle_json(self, method):
        try:
            target = urlsplit(self.path)
            query = parse_qs(target.query, keep_blank_values=True, errors='strict')
        except ValueError:
            self.send_json(400, {'error': 'invalid_url'})
            return
        try:
            body = self.read_body() if method == 'POST' else {}
            result = self.route(method, target.path, query, body)
        except Problem as error:
            result = error.status, error.body
        except sqlite3.Error as error:
            self.log_error('store operation failed: %s', error)
            result = 503, {'error': 'store_unavailable'}
        if result is not None:
            self.send_json(*result)

    def send_json(self, status, body):
        data = json_text(body).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


def local_server(port, handler):
    return ThreadingHTTPServer(('127.0.0.1', port), handler)


def server_url(server):
    return f'http://127.0.0.1:{server.server_port}'


@contextmanager
def running(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.03}, daemon=True)
        thread.start()
        try:
            yield server_url(server)
        finally:
            server.shutdown()
            thread.join()
