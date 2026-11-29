"""``Draft.headers`` against pidge's own server."""

import email.policy
import unittest
from collections.abc import Sequence
from email import message_from_bytes

from hamcrest import assert_that, contains_exactly, equal_to

from .. import calls
from ..drafts import Draft, Header
from ..transport import ToolError
from .mailbox import empty_mailbox


def draft_with(headers: Sequence[Header]) -> Draft:
    """Build a draft with extra headers.

    Args:
        headers: The headers.

    Returns:
        The draft.
    """
    return Draft(
        to=["x@example.com"],
        subject="Headers",
        body=".",
        sender="me@example.org",
        headers=headers,
    )


class TestHeaders(unittest.TestCase):
    """Extra headers go through ``send_email`` into the queued MIME."""

    def test_written(self) -> None:
        """Reply-To and a thrice-repeated header reach the MIME and read back."""
        mailbox = empty_mailbox(self)
        headers = [
            Header(name="Reply-To", value="me@example.com"),
            Header(name="X-Tag", value="a"),
            Header(name="X-Tag", value="b"),
            Header(name="X-Tag", value="c"),
        ]
        queued = calls.send_email(mailbox.session, draft_with(headers))
        key = f"outbox/{queued.outbox_id}/message.eml"
        parsed = message_from_bytes(
            mailbox.world.store.get(key).body, policy=email.policy.default
        )
        assert_that(str(parsed["Reply-To"]), equal_to("me@example.com"))
        assert_that(
            [str(value) for value in parsed.get_all("X-Tag", [])],
            contains_exactly("a", "b", "c"),
        )
        names = ["reply-to", "x-tag"]
        message = calls.get_message(mailbox.session, queued.outbox_id, names)
        assert_that(list(message.requested_headers), equal_to(headers))
        plain = calls.get_message(mailbox.session, queued.outbox_id)
        assert_that(plain.requested_headers, equal_to(()))

    def test_refused(self) -> None:
        """The server refuses a header it sets itself."""
        draft = draft_with([Header(name="Subject", value="other")])
        session = empty_mailbox(self).session
        try:
            calls.send_email(session, draft)
        except ToolError as error:
            message = str(error)
        else:  # pragma: no cover
            self.fail("send_email accepted a Subject header")
        assert_that(
            message, equal_to("header Subject is set by pidge and cannot be given")
        )
