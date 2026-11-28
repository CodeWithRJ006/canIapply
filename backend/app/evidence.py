import re
import unicodedata

CURLY_QUOTES_DASHES = {
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "–": "-",
    "—": "-",
    "−": "-",
}


def normalize_text(text: str) -> str:
    """Normalizes text:

    - NFKC Unicode normalization
    - casefold
    - unify curly quotes and dashes
    - collapse whitespace including newlines
    """
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text).casefold()
    for char, rep in CURLY_QUOTES_DASHES.items():
        norm = norm.replace(char, rep)
    # Collapse all whitespace sequences into a single space
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def find_quote_offsets(source_text: str, quote: str) -> tuple[bool, int, int]:
    """Tests if quote is a substring of source_text (after normalization)

    and returns (ok, start, end) character offsets mapped back into the ORIGINAL source_text.
    If not verified, returns (False, -1, -1).
    """
    if not source_text or not quote or not quote.strip():
        return False, -1, -1

    # Exact match first
    exact_idx = source_text.find(quote)
    if exact_idx != -1:
        return True, exact_idx, exact_idx + len(quote)

    # Normalized match
    norm_quote = normalize_text(quote)
    if not norm_quote:
        return False, -1, -1

    # Build character mapping from normalized characters to original indices
    # We walk source_text, applying the same normalization rules char by char
    norm_chars: list[str] = []
    char_map: list[int] = []  # norm_index -> original_index

    # We do a scan across source_text
    i = 0
    in_whitespace = False

    while i < len(source_text):
        c = source_text[i]
        c_nfkc = unicodedata.normalize("NFKC", c).casefold()
        for char, rep in CURLY_QUOTES_DASHES.items():
            c_nfkc = c_nfkc.replace(char, rep)

        # Check whitespace collapsing
        if c_nfkc.isspace():
            if not in_whitespace:
                if norm_chars:  # don't start with leading whitespace
                    norm_chars.append(" ")
                    char_map.append(i)
                in_whitespace = True
        else:
            in_whitespace = False
            for ch in c_nfkc:
                norm_chars.append(ch)
                char_map.append(i)
        i += 1

    norm_source = "".join(norm_chars).strip()
    if not norm_source:
        return False, -1, -1

    found_norm_idx = norm_source.find(norm_quote)
    if found_norm_idx == -1:
        return False, -1, -1

    start_orig = char_map[found_norm_idx]
    # End index is the original index of the last matching normalized char + 1
    end_norm_idx = found_norm_idx + len(norm_quote) - 1
    end_orig = char_map[end_norm_idx] + 1

    return True, start_orig, end_orig


def verify_quote_against_sources(
    quote: str, sources: list[str]
) -> tuple[bool, int, int, str | None]:
    """Verifies quote against a list of source texts (e.g.

    description, location_raw).
    Returns (ok, start, end, matching_source_text).
    """
    for src in sources:
        ok, start, end = find_quote_offsets(src, quote)
        if ok:
            return True, start, end, src
    return False, -1, -1, None
