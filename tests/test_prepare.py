from service import database, write
from tests.support import ExhibitTestCase


class PrepareTests(ExhibitTestCase):
    def test_v1_finalize_and_register_independent_grants(self):
        segment = self.expect(self.exhibit.get('/source', interview_id='Y01', segment_id='p1'))
        self.assertEqual(segment['text'], '渡口开始通电那晚，整条堤岸都亮了。')
        quote = self.finalize('那晚，整条堤岸都亮了。')
        self.assertEqual(quote['text'], '那晚，整条堤岸都亮了。')
        self.assertEqual(quote['source'], {'interview_id': 'Y01', 'segment_id': 'p1',
                                          'title': '老渡口的夜灯', 'segment_text': segment['text']})
        qid = quote['quote_id']
        self.assertEqual(self.expect(self.exhibit.get('/quote', quote_id=qid)), quote)
        self.assertEqual(self.grant('B', qid), {'grant_id': 'B', 'quote_ids': [qid]})
        self.assertEqual(self.grant('A', qid), {'grant_id': 'A', 'quote_ids': [qid]})
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=qid))['grant_ids'], ['A', 'B'])

    def test_v1_scope_identity(self):
        first = self.finalize('渡口开始通电')['quote_id']
        second = self.finalize('船班改在清晨出发', segment='p2')['quote_id']
        original = self.grant('A', first)
        wide = self.grant('M', second, first, first)
        self.assertEqual(wide, {'grant_id': 'M', 'quote_ids': [first, second]})
        self.assertEqual(self.grant('M', first, second), wide)
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=first))['grant_ids'], ['A', 'M'])
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=second))['grant_ids'], ['M'])
        conflict = self.expect(self.exhibit.post('/grant', grant_id='A', quote_ids=[second]), 409)
        self.assertEqual(conflict['error'], 'grant_scope_conflict')
        self.assertEqual(self.expect(self.exhibit.get('/grant', grant_id='A')), original)

    def test_v1_unknown_quote_rejects_entire_grant(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        error = self.expect(self.exhibit.post('/grant', grant_id='A', quote_ids=[qid, 'quote-999']), 404)
        self.assertEqual(error, {'error': 'unknown_quote', 'quote_id': 'quote-999'})
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=qid))['grant_ids'], [])
        self.expect(self.exhibit.get('/grant', grant_id='A'), 404)
        self.assertEqual(self.grant('A', qid)['quote_ids'], [qid])

    def test_v1_init_preserves_source_and_frozen_snapshot(self):
        frozen = self.finalize('渡口开始通电')
        with database(self.exhibit.issue_db) as db, write(db):
            db.execute("UPDATE interview_segments SET title = ?, text = ? WHERE interview_id = 'Y01' AND segment_id = 'p1'",
                       ('馆方修订', '修订后仅保留堤岸的记述。'))
            db.execute('INSERT INTO interview_segments VALUES (?, ?, ?, ?)', ('Y03', 'p1', '馆方新增', '新的段落。'))
            db.execute("DELETE FROM interview_segments WHERE interview_id = 'Y01' AND segment_id = 'p2'")
        self.exhibit.restart()
        self.exhibit.restart()
        amended = self.expect(self.exhibit.get('/source', interview_id='Y01', segment_id='p1'))
        self.assertEqual((amended['title'], amended['text']), ('馆方修订', '修订后仅保留堤岸的记述。'))
        added = self.expect(self.exhibit.get('/source', interview_id='Y03', segment_id='p1'))
        self.assertEqual(added['text'], '新的段落。')
        restored = self.expect(self.exhibit.get('/source', interview_id='Y01', segment_id='p2'))
        self.assertEqual(restored['text'], '那年夏天，船班改在清晨出发。')
        self.assertEqual(self.expect(self.exhibit.get('/quote', quote_id=frozen['quote_id'])), frozen)

    def test_v2_invalid_source_creates_no_quote(self):
        result = self.expect(self.exhibit.post('/finalize', text='渡口开始通电',
                                               source={'interview_id': 'missing', 'segment_id': 'p1'}), 422)
        self.assertEqual(result, {'error': 'invalid_source'})
        self.expect(self.exhibit.get('/quote', quote_id='quote-1'), 404)
        self.assertEqual(self.finalize('渡口开始通电')['quote_id'], 'quote-1')

    def test_v2_source_binding_requires_exact_segment_and_text(self):
        quote = self.finalize('渡口开始通电')
        wrong_segment = {'interview_id': 'Y01', 'segment_id': 'p2'}
        correct_segment = {'interview_id': 'Y01', 'segment_id': 'p1'}
        for text, source in [('渡口开始通电', wrong_segment), ('那晚,整条堤岸', correct_segment)]:
            with self.subTest(text=text, source=source):
                self.assertEqual(self.expect(self.exhibit.post('/finalize', text=text, source=source), 422),
                                 {'error': 'invalid_source'})
        self.expect(self.exhibit.get('/quote', quote_id='quote-2'), 404)
        self.assertEqual(self.expect(self.exhibit.get('/quote', quote_id=quote['quote_id'])), quote)
