"""An email forwarded as an attachment, as a ``message/rfc822`` part."""

from __future__ import annotations

import base64
import quopri
from collections.abc import Callable, Mapping
from email.message import MIMEPart

from ..mimeparse import parse_email
from .fakes import World, body

INNER_EML = (
    b"From: Bob <bob@example.com>\r\n"
    b"Subject: Original\r\n"
    b"Message-ID: <inner@example.com>\r\n"
    b"\r\n"
    b"The forwarded words.\r\n"
)

_OUTER = b"""\
From: Alice Example <alice@example.com>
To: Me <me@example.org>
Subject: Fwd: Original
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary="XYZ"

--XYZ
Content-Type: text/plain

See attached.
--XYZ
Content-Type: message/rfc822
Content-Transfer-Encoding: {encoding}
Content-Disposition: attachment; filename="fwd.eml"

{inner}
--XYZ--
"""

_ENCODERS: Mapping[str, Callable[[bytes], bytes]] = {
    "7bit": lambda data: data,
    "base64": base64.encodebytes,
    "quoted-printable": quopri.encodestring,
}


def forwarded_raw(encoding: str = "7bit") -> bytes:
    """Build a message that forwards :data:`INNER_EML` as an attachment.

    Args:
        encoding: The Content-Transfer-Encoding of the ``message/rfc822``
            part: ``7bit`` (as RFC 2046 requires), ``base64`` or
            ``quoted-printable`` (as some senders do anyway).

    Returns:
        The RFC 5322 bytes, with CRLF line endings.
    """
    outer = _OUTER.replace(b"\n", b"\r\n").replace(b"{encoding}", encoding.encode())
    return outer.replace(b"{inner}", _ENCODERS[encoding](INNER_EML))


def attached_part(raw: bytes) -> MIMEPart[str, str]:
    """Find the one attachment of a message.

    Args:
        raw: The message.

    Returns:
        Its attachment.
    """
    [part] = parse_email(raw).iter_attachments()
    return part


def stored_eml(world: World, ulid: str) -> bytes:
    """Read the stored attachment of a message built by :func:`forwarded_raw`.

    Args:
        world: The environment.
        ulid: The message's ULID.

    Returns:
        The stored bytes.
    """
    return body(world, f"msgs/{ulid}/attachments/1-fwd.eml")
