"""Checks on the extra headers ``send_email`` may add to outgoing mail."""

import email.policy
import re
from collections import Counter
from collections.abc import Mapping, Sequence

from . import arguments
from .compose import ExtraHeader
from .arguments import ToolError

HEADERS_SHAPE = "headers must be a list of {name, value} objects"
# RFC 5322 section 2.2: printable US-ASCII except the colon.
FIELD_NAME = re.compile(r"\A[!-9;-~]+\Z")
# Headers that pidge sets from other arguments, or itself.
RESERVED_HEADERS = frozenset(
    {
        "from",
        "to",
        "cc",
        "bcc",
        "subject",
        "date",
        "message-id",
        "in-reply-to",
        "references",
        "mime-version",
    }
)


def parse_header_item(item: Mapping[str, object]) -> ExtraHeader:
    """Read and check one ``headers`` entry.

    Args:
        item: ``{name, value}``.

    Returns:
        The header.

    Raises:
        ToolError: If the name is not an RFC 5322 field name, the value
            has a line break, or pidge sets the header itself.
    """
    if set(item) != {"name", "value"}:
        raise ToolError(HEADERS_SHAPE)
    name = arguments.text(item, "name")
    value = arguments.text(item, "value")
    if not FIELD_NAME.match(name):
        raise ToolError(f"header name {name!r} is not an RFC 5322 field name")
    if "\r" in value or "\n" in value:
        raise ToolError(f"header {name} must not contain line breaks")
    folded = name.lower()
    if folded in RESERVED_HEADERS or folded.startswith("content-"):
        raise ToolError(f"header {name} is set by pidge and cannot be given")
    return ExtraHeader(name=name, value=value)


def extra_headers(args: Mapping[str, object]) -> Sequence[ExtraHeader]:
    """Read and check the ``headers`` argument.

    Args:
        args: The tool arguments.

    Returns:
        The headers, in order.

    Raises:
        ToolError: If any entry is malformed or not allowed, or a header
            that may appear only once is repeated.
    """
    parsed = [
        parse_header_item(item)
        for item in arguments.objects(args, "headers", HEADERS_SHAPE)
    ]
    counts = Counter(entry.name.lower() for entry in parsed)
    for entry in parsed:
        limit = email.policy.default.header_max_count(entry.name)
        if limit is not None and counts[entry.name.lower()] > limit:
            raise ToolError(f"header {entry.name} may appear only {limit} time(s)")
    return parsed
