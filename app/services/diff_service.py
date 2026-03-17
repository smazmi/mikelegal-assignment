"""
Diff Service
============
Uses Python's built-in `difflib.SequenceMatcher` to produce a structured,
lawyer-readable comparison between two text versions.

Algorithm choice: SequenceMatcher (Ratcliff/Obershelp)
- Finds the longest common subsequences between two sequences of lines.
- Produces opcodes: equal / insert / delete / replace.
- We translate those into our DiffLine schema so the API consumer gets
  explicit before/after line numbers and change types — easy to render
  in a UI or print in a legal brief.
"""

import difflib

from app.schemas.document import DiffLine, DiffResult, LineChangeType


def compute_diff(
    doc_id: int,
    version_from: int,
    version_to: int,
    text_before: str,
    text_after: str,
) -> DiffResult:
    lines_before = text_before.splitlines()
    lines_after = text_after.splitlines()

    if text_before == text_after:
        return DiffResult(
            document_id=doc_id,
            version_from=version_from,
            version_to=version_to,
            is_identical=True,
            change_ratio=0.0,
            summary="The two versions are identical.",
            lines=[],
        )

    matcher = difflib.SequenceMatcher(None, lines_before, lines_after, autojunk=False)
    opcodes = matcher.get_opcodes()

    diff_lines: list[DiffLine] = []
    changed_line_count = 0

    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            for offset in range(i2 - i1):
                diff_lines.append(
                    DiffLine(
                        change_type=LineChangeType.unchanged,
                        line_number_before=i1 + offset + 1,
                        line_number_after=j1 + offset + 1,
                        content_before=lines_before[i1 + offset],
                        content_after=lines_after[j1 + offset],
                    )
                )

        elif tag == "insert":
            for offset in range(j2 - j1):
                diff_lines.append(
                    DiffLine(
                        change_type=LineChangeType.added,
                        line_number_before=None,
                        line_number_after=j1 + offset + 1,
                        content_before=None,
                        content_after=lines_after[j1 + offset],
                    )
                )
            changed_line_count += j2 - j1

        elif tag == "delete":
            for offset in range(i2 - i1):
                diff_lines.append(
                    DiffLine(
                        change_type=LineChangeType.removed,
                        line_number_before=i1 + offset + 1,
                        line_number_after=None,
                        content_before=lines_before[i1 + offset],
                        content_after=None,
                    )
                )
            changed_line_count += i2 - i1

        elif tag == "replace":
            # Pair up replaced lines; leftover become pure inserts or deletes
            before_chunk = lines_before[i1:i2]
            after_chunk = lines_after[j1:j2]
            pairs = min(len(before_chunk), len(after_chunk))

            for offset in range(pairs):
                diff_lines.append(
                    DiffLine(
                        change_type=LineChangeType.replaced,
                        line_number_before=i1 + offset + 1,
                        line_number_after=j1 + offset + 1,
                        content_before=before_chunk[offset],
                        content_after=after_chunk[offset],
                    )
                )

            # Remaining lines in the longer chunk
            for offset in range(pairs, len(before_chunk)):
                diff_lines.append(
                    DiffLine(
                        change_type=LineChangeType.removed,
                        line_number_before=i1 + offset + 1,
                        line_number_after=None,
                        content_before=before_chunk[offset],
                        content_after=None,
                    )
                )
            for offset in range(pairs, len(after_chunk)):
                diff_lines.append(
                    DiffLine(
                        change_type=LineChangeType.added,
                        line_number_before=None,
                        line_number_after=j1 + offset + 1,
                        content_before=None,
                        content_after=after_chunk[offset],
                    )
                )

            changed_line_count += max(len(before_chunk), len(after_chunk))

    total_lines = max(len(lines_before), len(lines_after), 1)
    change_ratio = round(changed_line_count / total_lines, 4)

    added = sum(1 for l in diff_lines if l.change_type == LineChangeType.added)
    removed = sum(1 for l in diff_lines if l.change_type == LineChangeType.removed)
    replaced = sum(1 for l in diff_lines if l.change_type == LineChangeType.replaced)

    summary = (
        f"{added} line(s) added, {removed} line(s) removed, "
        f"{replaced} line(s) replaced. "
        f"Overall change: {change_ratio * 100:.1f}% of content."
    )

    return DiffResult(
        document_id=doc_id,
        version_from=version_from,
        version_to=version_to,
        is_identical=False,
        change_ratio=change_ratio,
        summary=summary,
        lines=diff_lines,
    )


def is_significant_change(change_ratio: float, threshold: float) -> bool:
    """Return True only if the change ratio exceeds the configured threshold."""
    return change_ratio > threshold
