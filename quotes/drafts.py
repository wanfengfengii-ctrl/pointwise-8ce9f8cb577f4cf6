from dataclasses import dataclass

from service import Problem, required_text


@dataclass(frozen=True)
class QuoteDraft:
    text: str
    interview_id: str
    segment_id: str


def make_draft(text, source):
    text = required_text(text, 'text')
    if not isinstance(source, dict):
        raise Problem(422, 'invalid_source')
    try:
        interview_id = required_text(source.get('interview_id'), 'interview_id')
        segment_id = required_text(source.get('segment_id'), 'segment_id')
    except Problem:
        raise Problem(422, 'invalid_source') from None
    return QuoteDraft(text, interview_id, segment_id)
