from __future__ import annotations

from clipboard_ai.ui.diff import compute_diff_stats, compute_word_diff


def test_word_diff_preserves_whitespace_and_tracks_changes() -> None:
    original = "hey team pls send the q3 report asap"
    revised = "Hi team, please send the Q3 report soon."

    segments = compute_word_diff(original, revised)
    reconstructed_orig = "".join(s.text for s in segments if s.kind in {"equal", "delete"})
    reconstructed_rev = "".join(s.text for s in segments if s.kind in {"equal", "insert"})

    assert reconstructed_orig == original
    assert reconstructed_rev == revised
    assert any(s.kind == "delete" for s in segments)
    assert any(s.kind == "insert" for s in segments)

    stats = compute_diff_stats(original, revised)
    assert stats.added_words >= 4
    assert stats.removed_words >= 4
    assert stats.original_chars == len(original)
    assert stats.revised_chars == len(revised)


def test_word_diff_identical_text_has_single_equal_segment() -> None:
    segments = compute_word_diff("Same text.", "Same text.")
    assert len(segments) == 1
    assert segments[0].kind == "equal"
    assert segments[0].text == "Same text."

    stats = compute_diff_stats("Same text.", "Same text.")
    assert stats.added_words == 0
    assert stats.removed_words == 0
