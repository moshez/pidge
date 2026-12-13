"""Tests for MIME parsing."""

import email
import email.policy
import unittest
from email.message import EmailMessage

from hamcrest import assert_that, contains_exactly, contains_string, equal_to

from ..htmltext import html_to_text
from ..mimeparse import parse_date, parse_message
from ..mimeparts import sanitize_name
from .fakes import sample_raw
from .forwarded import INNER_EML, forwarded_raw


class TestParse(unittest.TestCase):
    """Headers, body and attachments come out of raw mail."""

    def test_plain_with_attachment(self) -> None:
        """A plain message with an attachment parses fully."""
        parsed = parse_message(sample_raw("Hi", "Hello there", {"r e/p.pdf": b"%PDF"}))
        headers = parsed.headers
        assert_that(headers.sender, equal_to("Alice Example <alice@example.com>"))
        assert_that(headers.to, contains_exactly("Me <me@example.org>"))
        assert_that(headers.cc, contains_exactly("bob@example.com"))
        assert_that(headers.date, equal_to(1_767_225_600))
        assert_that(headers.message_id, equal_to("<original@example.com>"))
        assert_that(parsed.body, contains_string("Hello there"))
        assert_that(parsed.attachments[0].name, equal_to("1-r_e_p.pdf"))
        assert_that(parsed.attachments[0].data, equal_to(b"%PDF"))

    def test_html_only(self) -> None:
        """An HTML-only body is converted to text."""
        message = EmailMessage()
        message["Subject"] = "x"
        message.set_content(
            "<html><head><style>p{}</style></head><body><p>One &amp; two</p>"
            "<div>three</div><script>bad()</script></body></html>",
            subtype="html",
        )
        parsed = parse_message(message.as_bytes())
        assert_that(parsed.body, equal_to("One & two\nthree"))
        assert_that(parsed.headers.date, equal_to(0))

    def test_no_body(self) -> None:
        """A message with only an attachment has an empty body."""
        message = EmailMessage()
        message.add_attachment(b"x", maintype="image", subtype="png")
        parsed = parse_message(message.as_bytes())
        assert_that(parsed.body, equal_to(""))
        assert_that(parsed.attachments[0].name, equal_to("1-part1"))

    def test_unknown_charset(self) -> None:
        """A body in a charset Python lacks is decoded rather than rejected."""
        raw = b"Content-Type: text/plain; charset=x-unknown\r\n\r\nhello \xe9"
        assert_that(parse_message(raw).body, equal_to("hello \ufffd"))

    def test_edge_values(self) -> None:
        """Small helpers behave at the edges."""
        assert_that(sanitize_name("..."), equal_to("attachment"))
        assert_that(parse_date("garbage"), equal_to(0))
        assert_that(html_to_text("<p>a</p><p>b</p>"), equal_to("a\nb"))


class TestForwardedAsAttachment(unittest.TestCase):
    """An attached email (``message/rfc822``) is stored as its bytes."""

    def test_attached_email(self) -> None:
        """The attached email is stored whole, not as an empty file."""
        attached = parse_message(forwarded_raw()).attachments
        assert_that([part.name for part in attached], contains_exactly("1-fwd.eml"))
        assert_that(attached[0].content_type, equal_to("message/rfc822"))
        assert_that(attached[0].data, equal_to(INNER_EML))

    def test_built_by_python(self) -> None:
        """An email attached by ``add_attachment`` round-trips."""
        inner = email.message_from_bytes(INNER_EML, policy=email.policy.default)
        outer = EmailMessage()
        outer.set_content("See attached.")
        outer.add_attachment(inner)
        attached = parse_message(outer.as_bytes()).attachments
        assert_that(attached[0].name, equal_to("1-part1"))
        assert_that(attached[0].data, equal_to(INNER_EML))

    def test_encoded_attached_email(self) -> None:
        """A base64 or quoted-printable attached email is decoded."""
        for encoding in ("base64", "quoted-printable"):
            attached = parse_message(forwarded_raw(encoding)).attachments
            assert_that(attached[0].data, equal_to(INNER_EML))
