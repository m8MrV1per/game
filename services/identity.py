import re
import unicodedata


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def valid_name(value):
    name = normalize(value) if isinstance(value, str) else ""
    if not re.fullmatch(r"[\w][\w -]{2,23}", name):
        return None
    return name
