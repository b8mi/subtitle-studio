import re

from .models import Subtitle, format_timestamp, parse_timestamp


def _blocks(text):
    normalized = str(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    return [block for block in re.split(r"\n[ \t]*\n", normalized) if block.strip()]


def _read_timing_line(line):
    if "-->" not in line:
        return None

    left, right = line.split("-->", 1)
    start = left.strip()
    right_parts = right.strip().split()
    if not right_parts:
        return start, "", ""

    end = right_parts[0]
    settings = " ".join(right_parts[1:])
    return start, end, settings


def parse_srt(text):
    subtitles = []

    for block in _blocks(text):
        lines = block.split("\n")
        timing_index = next((index for index, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue

        timing = _read_timing_line(lines[timing_index])
        if timing is None:
            continue

        start, end, settings = timing
        identifier = lines[timing_index - 1].strip() if timing_index > 0 else ""
        cue_text = "\n".join(lines[timing_index + 1:]).rstrip()

        subtitles.append(Subtitle(start, end, cue_text, identifier, settings))

    return subtitles


def parse_vtt(text):
    subtitles = []
    blocks = _blocks(text)

    for block_index, block in enumerate(blocks):
        lines = block.split("\n")

        if block_index == 0 and lines and lines[0].lstrip("\ufeff").startswith("WEBVTT"):
            lines = lines[1:]
            if not any("-->" in line for line in lines):
                continue

        if not lines:
            continue

        first_line = lines[0].strip()
        if first_line.startswith("NOTE") or first_line in {"STYLE", "REGION"}:
            continue

        timing_index = next((index for index, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue

        timing = _read_timing_line(lines[timing_index])
        if timing is None:
            continue

        start, end, settings = timing
        identifier = lines[timing_index - 1].strip() if timing_index > 0 else ""
        cue_text = "\n".join(lines[timing_index + 1:]).rstrip()

        subtitles.append(Subtitle(start, end, cue_text, identifier, settings))

    return subtitles


def serialize_srt(subtitles):
    blocks = []

    for index, subtitle in enumerate(subtitles, start=1):
        start_ms = parse_timestamp(subtitle.start)
        end_ms = parse_timestamp(subtitle.end)
        if start_ms is None or end_ms is None or end_ms <= start_ms:
            raise ValueError(f"Subtitle {index} has an invalid timestamp range.")

        start = format_timestamp(start_ms, ",")
        end = format_timestamp(end_ms, ",")
        blocks.append(f"{index}\n{start} --> {end}\n{subtitle.text.rstrip()}")

    return "\n\n".join(blocks) + ("\n" if blocks else "")


def serialize_vtt(subtitles):
    blocks = []

    for index, subtitle in enumerate(subtitles, start=1):
        start_ms = parse_timestamp(subtitle.start)
        end_ms = parse_timestamp(subtitle.end)
        if start_ms is None or end_ms is None or end_ms <= start_ms:
            raise ValueError(f"Subtitle {index} has an invalid timestamp range.")

        lines = []
        if subtitle.identifier.strip():
            lines.append(subtitle.identifier.strip())

        timing = f"{format_timestamp(start_ms, '.')} --> {format_timestamp(end_ms, '.')}"
        if subtitle.settings.strip():
            timing = f"{timing} {subtitle.settings.strip()}"

        lines.append(timing)
        lines.append(subtitle.text.rstrip())
        blocks.append("\n".join(lines))

    return "WEBVTT\n\n" + "\n\n".join(blocks) + ("\n" if blocks else "")


def parse_file_content(text, file_format):
    if file_format.lower() == "vtt":
        return parse_vtt(text)
    return parse_srt(text)


def serialize_file_content(subtitles, file_format):
    if file_format.lower() == "vtt":
        return serialize_vtt(subtitles)
    return serialize_srt(subtitles)
