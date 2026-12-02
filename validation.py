from .models import parse_timestamp


def validate_subtitles(subtitles):
    issues = []
    valid_ranges = []
    overlap_pairs = set()

    for index, subtitle in enumerate(subtitles):
        start = parse_timestamp(subtitle.start)
        end = parse_timestamp(subtitle.end)

        if start is None:
            issues.append((index, "error", "Invalid start timestamp"))
        if end is None:
            issues.append((index, "error", "Invalid end timestamp"))

        if start is not None and end is not None:
            if end <= start:
                issues.append((index, "error", "End time must be after start time"))
            else:
                valid_ranges.append((start, end, index))

        if not subtitle.text.strip():
            issues.append((index, "warning", "Subtitle text is empty"))

    valid_ranges.sort(key=lambda item: (item[0], item[1]))
    active = []

    for start, end, index in valid_ranges:
        active = [entry for entry in active if entry[1] > start]
        for previous_start, previous_end, previous_index in active:
            pair = tuple(sorted((index, previous_index)))
            if pair not in overlap_pairs:
                overlap_pairs.add(pair)
                issues.append((previous_index, "warning", f"Overlaps subtitle {index + 1}"))
                issues.append((index, "warning", f"Overlaps subtitle {previous_index + 1}"))
        active.append((start, end, index))

    issues.sort(key=lambda item: (item[0], 0 if item[1] == "error" else 1, item[2]))
    return issues
