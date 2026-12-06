from dataclasses import dataclass

from quotes.drafts import QuoteDraft
from quotes.store import read_interview_segment
from service import Problem


@dataclass(frozen=True)
class VerifiedSource:
    interview_id: str
    segment_id: str
    title: str
    segment_text: str


def verify_source(db, draft: QuoteDraft):
    segment = read_interview_segment(db, draft.interview_id, draft.segment_id)
    if segment is None or draft.text not in segment['text']:
        raise Problem(422, 'invalid_source')
    return VerifiedSource(segment['interview_id'], segment['segment_id'], segment['title'], segment['text'])
