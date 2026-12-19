"""A conservative subset of spreadsheet display formats for read-only previews."""

from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from xml.etree import ElementTree as ET


# The preview normalizes dates to ISO order instead of guessing the Excel locale.
_BUILTIN = {
    "1": "0", "2": "0.00", "3": "#,##0", "4": "#,##0.00", "9": "0%", "10": "0.00%",
    "14": "date", "15": "date", "16": "date", "17": "date",
    "18": "time", "19": "time", "20": "time", "21": "time", "22": "datetime",
    "46": "duration",
}
_NUMBER = re.compile(r"(#,##0|0{1,16})(?:\.(0{1,10}))?(%)?")


def _custom_format(code: str) -> str:
    if len(code) > 120:
        return ""
    code = code.strip().lower().removesuffix(";@")
    if _NUMBER.fullmatch(code):
        return code
    if code in {"[h]:mm:ss", "[hh]:mm:ss"}:
        return "duration"
    # Limit recognition to date/time tokens, separators, and known localized units.
    # Literal units such as 0"m", escaped percent signs and conditional formats stay raw.
    code = re.sub(r"^\[\$-[\w-]+\]", "", code)
    code = re.sub(r'"([年月日时分秒])"', r"\1", code)
    code = re.sub(r"\\([-/. :])", r"\1", code)
    code = code.replace("am/pm", "").strip()
    if not re.fullmatch(r"[ymdhs年月日时分秒./: -]+", code):
        return ""
    has_date = "y" in code or "d" in code
    has_time = "h" in code or "s" in code
    if has_date:
        return "datetime" if has_time else "date"
    return "time" if has_time else ""


def read_formats(styles: ET.Element) -> list[str]:
    custom = {
        fmt.get("numFmtId"): _custom_format(fmt.get("formatCode", ""))
        for fmt in styles.iterfind("./{*}numFmts/{*}numFmt")
    }
    formats = []
    for xf in styles.iterfind("./{*}cellXfs/{*}xf"):
        key = xf.get("numFmtId", "0")
        formats.append("" if xf.get("applyNumberFormat") in {"0", "false"}
                       else custom.get(key, _BUILTIN.get(key, "")))
    return formats


def _serial(value: Decimal, mode: str, epoch_1904: bool) -> str | None:
    if not 0 <= value < 3_000_000:
        return None
    days = int(value)
    clock = ""
    if mode != "date":
        seconds = int(((value - days) * 86400).to_integral_value(rounding=ROUND_HALF_UP))
        if mode == "duration":
            seconds += days * 86400
        elif seconds == 86400:
            days += 1
            seconds = 0
        hours, rest = divmod(seconds, 3600)
        minutes, seconds = divmod(rest, 60)
        clock = f"{hours:02}:{minutes:02}:{seconds:02}"
        if mode in {"time", "duration"}:
            return clock
    if epoch_1904:
        day = date(1904, 1, 1) + timedelta(days=days)
    else:
        # Serial 60 is Excel's fictitious leap day. Avoid inventing a valid date.
        if days in (0, 60):
            return None
        day = date(1899, 12, 31) + timedelta(days=days - int(days > 60))
    return f"{day} {clock}" if clock else str(day)


def display_number(raw: str, style: str, formats: list[str], epoch_1904: bool) -> str:
    if not raw or len(raw) > 48 or len(style) > 8 or not style.isdecimal():
        return raw
    idx = int(style)
    if idx >= len(formats) or not formats[idx]:
        return raw
    mode = formats[idx]
    try:
        value = Decimal(raw)
        if not value.is_finite() or abs(value.adjusted()) > 20:
            return raw
        if mode in {"date", "time", "datetime", "duration"}:
            return _serial(value, mode, epoch_1904) or raw
        number = _NUMBER.fullmatch(mode)
        if not number:
            return raw
        digits, fraction, percent = number.groups()
        if percent:
            value *= 100
        places = len(fraction or "")
        rounded = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        if digits.startswith("#"):
            text = f"{rounded:,.{places}f}"
        else:
            whole, dot, tail = format(abs(rounded), "f").partition(".")
            text = ("-" if rounded < 0 else "") + whole.zfill(len(digits)) + dot + tail
        return text + (percent or "")
    except (InvalidOperation, OverflowError, ValueError):
        return raw
