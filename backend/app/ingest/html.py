import re

from selectolax.lexbor import LexborHTMLParser


def html_to_text(html_content: str | None) -> str:
    """Converts HTML content to cleaned plain text with selectolax.

    - Keeps paragraph and list-item breaks
    - Collapses whitespace
    - Strips scripts and styles
    """
    if not html_content or not html_content.strip():
        return ""

    parser = LexborHTMLParser(html_content)

    # Strip script and style tags
    for tag in parser.css("script, style"):
        tag.decompose()

    # Insert newlines before block/break elements
    for tag in parser.css("p, div, h1, h2, h3, h4, h5, h6, tr"):
        tag.insert_after("\n\n")

    for tag in parser.css("br"):
        tag.insert_after("\n")

    for tag in parser.css("li"):
        tag.insert_before("• ")
        tag.insert_after("\n")

    text = parser.text(separator=" ", strip=True)

    # Normalize newlines and whitespace
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    # Collapse multiple consecutive blank lines into a single blank line
    cleaned_lines: list[str] = []
    prev_blank = False
    for line in lines:
        if not line:
            if not prev_blank:
                cleaned_lines.append("")
                prev_blank = True
        else:
            cleaned_lines.append(line)
            prev_blank = False

    return "\n".join(cleaned_lines).strip()
