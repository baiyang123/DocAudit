import re
from io import BytesIO
from typing import Any, Dict, Optional

from docx import Document


def normalize_text(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"[\s\r\n\t，。；：、（）()【】\[\]“”\"'`《》<>.,;:!?！？]", "", text)


def _score_match(needle: str, haystack: str) -> int:
    if not needle or not haystack:
        return 0
    if needle in haystack:
        return len(needle) * 4
    chunks = [needle[i:i + 8] for i in range(0, max(len(needle) - 7, 1), 4)]
    return sum(len(chunk) for chunk in chunks if chunk and chunk in haystack)


def locate_text_in_docx(file_content: bytes, filename: str, search_text: str) -> Optional[Dict[str, Any]]:
    if not search_text or not filename.lower().endswith(".docx"):
        return None

    needle = normalize_text(search_text)
    if len(needle) < 4:
        return None

    try:
        doc = Document(BytesIO(file_content))
    except Exception:
        return None

    best: Optional[Dict[str, Any]] = None
    best_score = 0

    for idx, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        score = _score_match(needle, normalize_text(text))
        if score > best_score:
            best_score = score
            best = {
                "type": "paragraph",
                "paragraph_index": idx,
                "text": text,
                "match_text": search_text,
            }

    for table_idx, table in enumerate(doc.tables):
        for row_idx, row in enumerate(table.rows):
            for col_idx, cell in enumerate(row.cells):
                text = cell.text.strip()
                score = _score_match(needle, normalize_text(text))
                if score > best_score:
                    best_score = score
                    best = {
                        "type": "table",
                        "table_index": table_idx,
                        "row": row_idx,
                        "col": col_idx,
                        "text": text,
                        "match_text": search_text,
                    }

    min_score = min(max(len(needle) // 3, 4), 16)
    return best if best_score >= min_score else None


def attach_docx_location(item: Dict[str, Any], file_content: bytes, filename: str, *text_keys: str) -> Dict[str, Any]:
    for key in text_keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            location = locate_text_in_docx(file_content, filename, value)
            if location:
                item["location"] = location
                return item
    return item
