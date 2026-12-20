"""Privacy helpers. Personal data is scrubbed BEFORE text is indexed or displayed."""
import re

_PHONE = re.compile(r"(?:\+?92|0)[\s-]?3\d{2}[\s-]?\d{7}")
_CNIC = re.compile(r"\b\d{5}-?\d{7}-?\d\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def mask_pii(text: str) -> str:
    """Replace phone numbers, CNIC numbers and e-mail addresses with placeholders."""
    if not isinstance(text, str):
        return ""
    text = _EMAIL.sub("[email hidden]", text)
    text = _CNIC.sub("[id hidden]", text)
    text = _PHONE.sub("[phone hidden]", text)
    return text


def mask_contact(contact: str) -> str:
    """Show only the last two characters of a contact string, e.g. '*********67'."""
    if not isinstance(contact, str) or len(contact) < 3:
        return "hidden"
    return "*" * (len(contact) - 2) + contact[-2:]
