import socket
import sqlite3
import unittest
from collections import deque
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import partial
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from urllib.parse import urlsplit

from display.http import DisplayHandler, run_display
from issue.http import SAMPLE_FILE, IssuanceHandler, run_issuance
from service import JsonHandler, database, endpoint, json_request, local_server, running

TOKEN = 'exhibit-test-link'


def cut_connection(handler):
    handler.close_connection = True
    try:
        handler.connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


@dataclass
class Barrier:
    entered: Event = field(default_factory=Event)
    release: Event = field(default_factory=Event)
    finished: Event = field(default_factory=Event)

    def wait_for_release(self):
        self.entered.set()
        if not self.release.wait(12):
            raise RuntimeError('HTTP test barrier was not released')


class Gates:
    def __init__(self):
        self.lock = Lock()
        self.scheduled = {}
        self.barriers = []

    def add(self, stage, method, path, value=True):
        with self.lock:
            queue = self.scheduled.setdefault((stage, method, path), deque())
            queue.append(value)
            if isinstance(value, Barrier):
                self.barriers.append(value)
        return value

    def take(self, stage, method, path):
        with self.lock:
            queue = self.scheduled.get((stage, method, path))
            return queue.popleft() if queue else None

    def release_all(self):
        for barrier in self.barriers:
            barrier.release.set()


class ScreenRelay(JsonHandler):
    def __init__(self, *args, upstream, gates, **kwargs):
        self.upstream = upstream
        self.gates = gates
        super().__init__(*args, **kwargs)

    def route(self, method, path, query, body):
        if self.gates.take('before_forward', method, path):
            cut_connection(self)
            return None
        try:
            result = json_request(self.upstream, method, self.path, body if method == 'POST' else None,
                                  token=self.headers.get('X-Exhibit-Link'))
        except (OSError, HTTPException):
            cut_connection(self)
            return None
        pause = self.gates.take('pause_reply', method, path)
        if pause is not None:
            try:
                pause.wait_for_release()
            finally:
                pause.finished.set()
        if self.gates.take('drop_reply', method, path):
            cut_connection(self)
            return None
        return result


class Exhibit:
    def __init__(self, root):
        self.issue_db = root / 'issue.sqlite3'
        self.display_db = root / 'display.sqlite3'
        self.gates = Gates()
        self.stack = ExitStack()

    def start(self):
        gates = self.gates

        class PausedDisplayHandler(DisplayHandler):
            def open_db(self):
                pause = gates.take('before_commit', self.command, urlsplit(self.path).path)
                if pause is None:
                    return super().open_db()
                request = self

                class PausedConnection(sqlite3.Connection):
                    def commit(connection):
                        cut_connection(request)
                        try:
                            pause.wait_for_release()
                            super().commit()
                        finally:
                            pause.finished.set()

                return database(self.db_path, factory=PausedConnection)

        class GatedIssuanceHandler(IssuanceHandler):
            def send_json(self, status, body):
                if gates.take('issue_reply', self.command, urlsplit(self.path).path):
                    cut_connection(self)
                    return
                super().send_json(status, body)

        screen = run_display(self.display_db, TOKEN, port=0, handler=PausedDisplayHandler)
        self.screen_url = self.stack.enter_context(running(screen))
        relay = local_server(0, partial(ScreenRelay, upstream=self.screen_url, gates=gates))
        relay_url = self.stack.enter_context(running(relay))
        issuer = run_issuance(self.issue_db, relay_url, TOKEN, port=0, sample_file=SAMPLE_FILE,
                              handler=GatedIssuanceHandler)
        self.issue_url = self.stack.enter_context(running(issuer))

    def stop(self):
        self.gates.release_all()
        self.stack.close()

    def restart(self):
        self.stop()
        self.start()

    def post(self, path, **body):
        return json_request(self.issue_url, 'POST', path, body)

    def get(self, path, **query):
        return json_request(self.issue_url, 'GET', endpoint(path, **query))

    def screen(self, method, path, body=None, **query):
        return json_request(self.screen_url, method, endpoint(path, **query), body, token=TOKEN)


class ExhibitTestCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='oral-history-test-'))
        self.exhibit = Exhibit(Path(directory))
        self.addCleanup(self.exhibit.stop)
        self.exhibit.start()

    def expect(self, response, status=200):
        code, payload = response
        self.assertEqual(code, status, payload)
        return payload

    def finalize(self, text, *, interview='Y01', segment='p1'):
        return self.expect(self.exhibit.post('/finalize', text=text,
                                           source={'interview_id': interview, 'segment_id': segment}), 201)

    def grant(self, grant_id, *quote_ids):
        return self.expect(self.exhibit.post('/grant', grant_id=grant_id, quote_ids=list(quote_ids)))

    def enqueue(self, quote_id, operation_id):
        return self.expect(self.exhibit.post('/enqueue', quote_id=quote_id,
                                             operation_id=operation_id))['ticket_id']

    def show(self, ticket_id, *, status=200):
        return self.expect(self.exhibit.post('/show', ticket_id=ticket_id), status)

    def history(self):
        return self.expect(self.exhibit.screen('GET', '/screen/history'))['appearances']

    def report(self):
        return self.expect(self.exhibit.post('/close', session_id='exhibit'))
