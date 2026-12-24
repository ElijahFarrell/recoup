"""Milestone 8: approve on your phone while the CLI rejects; exactly one decision wins."""

import pytest
from sqlalchemy import func, select

from recoup.approvals import ApprovalAlreadyDecided, decide, record_interrupt
from recoup.models import Approval, InboxItem
from recoup.testing import make_case


def test_second_decision_loses(database):
    case_id = make_case(database)
    with database.transaction() as session:
        approval_id = record_interrupt(session, case_id, "interrupt-1", {"name": "send_email", "args": {}}).id

    with database.transaction() as session:
        decide(session, approval_id, "approve", via="web", by="dev-user")
    with pytest.raises(ApprovalAlreadyDecided), database.transaction() as session:
        decide(session, approval_id, "reject", via="cli", by="dev-user")

    with database.transaction() as session:
        assert session.get_one(Approval, approval_id).status == "approved"
        resume_inputs = select(func.count()).select_from(InboxItem).where(InboxItem.kind == "approval_decision")
        assert session.scalar(resume_inputs) == 1, "only one resume may be queued"
