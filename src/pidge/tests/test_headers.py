"""Tests for extra headers on outgoing mail."""

import email.policy
import unittest
from collections.abc import Sequence
from email import message_from_bytes

from hamcrest import assert_that, contains_exactly, equal_to, has_length, starts_with

from .. import jsonvalue
from ..compose import Draft, ExtraHeader
from ..extraheaders import extra_headers
from ..outbox import activate, enqueue
from .checks import failure
from .fakes import make_world
from .flaky import GOOD
from .mcpclient import Client, error_text, structured

REPLY_TO = {"name": "Reply-To", "value": "Moshé <me@example.com>"}
ACCEPTED = [
    REPLY_TO,
    {"name": "X-Tag", "value": "one"},
    {"name": "x-tag", "value": ""},
    {"name": "List-Unsubscribe", "value": "<mailto:u@example.org>"},
]
RESERVED = [
    "From",
    "to",
    "CC",
    "Bcc",
    "Subject",
    "Date",
    "Message-ID",
    "In-Reply-To",
    "References",
    "MIME-Version",
    "Content-Type",
    "content-transfer-encoding",
]
OUTGOING = Draft(
    to=["alice@example.com"],
    subject="Hi",
    body=".",
    headers=[
        ExtraHeader(name="Reply-To", value="Moshé <me@example.com>"),
        ExtraHeader(name="X-Tag", value="first"),
        ExtraHeader(name="X-Tag", value="zweite Größe"),
    ],
)


def header_error(headers: object) -> str:
    """Check a ``headers`` argument that should be refused.

    Args:
        headers: The argument.

    Returns:
        The error message.
    """
    return str(failure(lambda: extra_headers({"headers": headers})))


class TestValidation(unittest.TestCase):
    """The checks on the ``headers`` argument."""

    def test_accepted(self) -> None:
        """Order is kept, custom names may repeat, and values may be anything."""
        parsed = extra_headers({"headers": ACCEPTED})
        assert_that(
            [(header.name, header.value) for header in parsed],
            contains_exactly(
                ("Reply-To", "Moshé <me@example.com>"),
                ("X-Tag", "one"),
                ("x-tag", ""),
                ("List-Unsubscribe", "<mailto:u@example.org>"),
            ),
        )
        assert_that(extra_headers({}), has_length(0))

    def test_names(self) -> None:
        """Names must be RFC 5322 field names."""
        for name in ["", "X Tag", "X:Tag", "Tag\n", "Ünï", "X\x7f"]:
            error = header_error([{"name": name, "value": "v"}])
            assert_that(error, starts_with(f"header name {name!r} is not an RFC 5322"))

    def test_line_breaks(self) -> None:
        """Values must not contain CR or LF."""
        for value in ["a\r\nBcc: b@example.com", "a\nb", "a\rb"]:
            error = header_error([{"name": "X-Tag", "value": value}])
            assert_that(error, equal_to("header X-Tag must not contain line breaks"))

    def test_reserved(self) -> None:
        """Headers pidge sets itself are refused, in any case."""
        for reserved in RESERVED:
            error = header_error([{"name": reserved, "value": "v"}])
            assert_that(
                error,
                equal_to(f"header {reserved} is set by pidge and cannot be given"),
            )

    def test_single_instance(self) -> None:
        """A header RFC 5322 allows once cannot repeat."""
        error = header_error([REPLY_TO, {"name": "reply-to", "value": "x@y.org"}])
        assert_that(error, equal_to("header Reply-To may appear only 1 time(s)"))

    def test_shape(self) -> None:
        """Malformed entries are refused."""
        shape = "headers must be a list of {name, value} objects"
        cases: Sequence[tuple[object, str]] = [
            ("Reply-To: x", shape),
            (["Reply-To"], shape),
            ([{"name": "X-A"}], shape),
            ([{"name": "X-A", "value": "v", "extra": 1}], shape),
            ([{"name": "X-A", "value": 3}], "value must be a string"),
        ]
        for headers, message in cases:
            assert_that(header_error(headers), equal_to(message))


class TestSending(unittest.TestCase):
    """Extra headers in the message handed to SES."""

    def test_written(self) -> None:
        """Reply-To and a repeated header go out; non-ASCII is RFC 2047 encoded."""
        raw = self.sent()
        head = raw.partition(b"\r\n\r\n")[0]
        assert_that(head.isascii(), equal_to(True))
        assert_that(
            [line for line in head.split(b"\r\n") if line.startswith(b"Reply-To")],
            contains_exactly(b"Reply-To: =?utf-8?q?Mosh=C3=A9?= <me@example.com>"),
        )
        parsed = message_from_bytes(raw, policy=email.policy.default)
        assert_that(str(parsed["Reply-To"]), equal_to("Moshé <me@example.com>"))
        assert_that(
            [str(value) for value in parsed.get_all("X-Tag", [])],
            contains_exactly("first", "zweite Größe"),
        )

    def sent(self) -> bytes:
        """Queue and send the draft with extra headers.

        Returns:
            The MIME handed to SES.
        """
        world = make_world(self)
        outbox_id = enqueue(world.context, OUTGOING)
        activate(world.context, outbox_id)
        [(raw, _)] = world.sender.deliveries()
        return raw


class TestTool(unittest.TestCase):
    """The ``headers`` argument of ``send_email``, through MCP."""

    def setUp(self) -> None:
        """Create a client."""
        world = make_world(self)
        self.client = Client.create(world, GOOD)

    def test_read_back(self) -> None:
        """get_message returns each requested header, repeats and all."""
        sent = [REPLY_TO, {"name": "X-Tag", "value": "a"}]
        queued = self.client.call(
            "send_email",
            {
                "to": ["a@example.com"],
                "subject": "x",
                "headers": [*sent, {"name": "X-Tag", "value": "b"}],
            },
        )
        outbox_id = structured(queued)["outbox_id"]
        names = ["reply-to", "X-TAG", "X-Missing"]
        stored = self.client.call("get_message", {"id": outbox_id, "headers": names})
        plain = self.client.call("get_message", {"id": outbox_id})
        found = jsonvalue.get_list(structured(stored), "requested_headers")
        assert_that(list(found), equal_to([*sent, {"name": "X-Tag", "value": "b"}]))
        assert_that(
            jsonvalue.get_list(structured(plain), "requested_headers"), has_length(0)
        )

    def test_refused(self) -> None:
        """One bad header refuses the whole send, and nothing is queued."""
        bad = [REPLY_TO, {"name": "Bcc", "value": "x@example.org"}]
        refused = self.client.call(
            "send_email", {"to": ["a@example.com"], "subject": "x", "headers": bad}
        )
        assert_that(
            error_text(refused),
            equal_to("header Bcc is set by pidge and cannot be given"),
        )
        store = self.client.services.context.store
        assert_that(store.list("outbox/", 10), has_length(0))
