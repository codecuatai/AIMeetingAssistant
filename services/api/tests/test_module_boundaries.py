import pytest

from app.modules.meetings.lifecycle import InvalidMeetingTransition, MeetingStatus, transition
from app.modules.transcript.aliasing import assign_source_aliases


def test_meeting_lifecycle_rejects_invalid_transition() -> None:
    with pytest.raises(InvalidMeetingTransition):
        transition(MeetingStatus.CREATED, MeetingStatus.EXPORTED)


def test_source_aliases_are_meeting_local_and_deterministic() -> None:
    assert assign_source_aliases(["utterance-a", "utterance-b"]) == {"utterance-a": "s1", "utterance-b": "s2"}
