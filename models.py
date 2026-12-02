from dataclasses import dataclass
import re


_TIMESTAMP_PATTERN = re.compile(r"^(?:(\d+):)?(\d{2}):(\d{2})[,.](\d{1,3})$")


def parse_timestamp(value):
    value = str(value).strip()
    match = _TIMESTAMP_PATTERN.fullmatch(value)
    if not match:
        return None

    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    milliseconds = int(match.group(4).ljust(3, "0"))

    if minutes > 59 or seconds > 59:
        return None

    return (((hours * 60) + minutes) * 60 + seconds) * 1000 + milliseconds


def format_timestamp(milliseconds, separator=","):
    if milliseconds is None or milliseconds < 0:
        raise ValueError("Timestamp must be a non-negative number of milliseconds.")

    total_seconds, millis = divmod(int(milliseconds), 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{millis:03d}"


def parse_duration(value):
    value = str(value).strip()
    sign = 1
    if value.startswith("-"):
        sign = -1
        value = value[1:].strip()
    elif value.startswith("+"):
        value = value[1:].strip()

    milliseconds = parse_timestamp(value)
    if milliseconds is None:
        return None

    return sign * milliseconds


@dataclass
class Subtitle:
    start: str
    end: str
    text: str
    identifier: str = ""
    settings: str = ""

    @property
    def start_ms(self):
        return parse_timestamp(self.start)

    @property
    def end_ms(self):
        return parse_timestamp(self.end)

    @property
    def duration_ms(self):
        if self.start_ms is None or self.end_ms is None:
            return None
        return self.end_ms - self.start_ms
