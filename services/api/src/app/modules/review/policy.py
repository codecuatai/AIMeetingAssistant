from app.modules.meetings.lifecycle import MeetingStatus


class ReviewBlocked(ValueError):
    """Raised when a human confirmation command cannot be accepted."""


def ensure_confirmation_allowed(status: MeetingStatus, has_unresolved_evidence: bool) -> None:
    if status != MeetingStatus.VERIFIED_READY:
        raise ReviewBlocked("meeting must be VERIFIED_READY before human confirmation")
    if has_unresolved_evidence:
        raise ReviewBlocked("all evidence failures must be reviewed before confirmation")
