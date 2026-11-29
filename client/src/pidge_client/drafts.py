"""``send_email`` arguments: the draft, its attachments and extra headers."""

import dataclasses
from collections.abc import Sequence


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class AttachFrom:
    """An attachment of a stored message, to attach to an outgoing one.

    Attributes:
        id: The stored message's ID.
        name: The attachment's stored name.
    """

    id: str
    name: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class AttachUpload:
    """A file uploaded through ``put_attachment``, to attach to an outgoing one.

    Attributes:
        upload: The upload ID.
    """

    upload: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Header:
    """An extra header for an outgoing message, such as ``Reply-To``.

    Attributes:
        name: The field name (an RFC 5322 name pidge does not set itself).
        value: The field body, without line breaks; non-ASCII is fine.
    """

    name: str
    value: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Draft:
    """``send_email`` arguments.

    Attributes:
        to: The recipients.
        subject: The subject.
        body: The plain-text body.
        cc: Cc recipients.
        blind: Bcc recipients (the tool's ``bcc``).
        in_reply_to_id: The ID of the message this replies to.
        sender: The From address, under the mail domain (the tool's ``from``).
        attach_from: Attachments to copy from stored messages, and uploads.
        headers: Extra headers, in order; a name may repeat. The server
            refuses the whole send if any is invalid.
    """

    to: Sequence[str]
    subject: str
    body: str
    cc: Sequence[str] | None = None
    blind: Sequence[str] | None = None
    in_reply_to_id: str | None = None
    sender: str | None = None
    attach_from: Sequence[AttachFrom | AttachUpload] | None = None
    headers: Sequence[Header] | None = None
