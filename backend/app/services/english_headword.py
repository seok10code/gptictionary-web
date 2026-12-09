"""Validate a headword before automatically saving it to the English wordbook."""
import re


def is_english_headword(value):
    return bool(
        isinstance(value, str)
        and re.search(r"[A-Za-z]", value)
        and not re.search(r"[가-힣ㄱ-ㅎㅏ-ㅣᄀ-ᇿ]", value)
    )
