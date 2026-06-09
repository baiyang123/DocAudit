import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.parsers import document_parser
from app.services.document_intelligence import IMAGE_EXTENSIONS, document_intelligence


@dataclass
class ReadableTextResult:
    text: str
    filename: str = ""
    source: str = "unknown"
    is_scanned: bool = False
    pages: List[Dict[str, Any]] = field(default_factory=list)
    tables: List[Dict[str, Any]] = field(default_factory=list)
    has_tables: bool = False
    warnings: List[str] = field(default_factory=list)
    quality: Dict[str, Any] = field(default_factory=dict)
    header_info: Dict[str, Any] = field(default_factory=dict)
    field_details: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    needs_review: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "filename": self.filename,
            "source": self.source,
            "is_scanned": self.is_scanned,
            "pages": self.pages,
            "tables": self.tables,
            "has_tables": self.has_tables,
            "warnings": self.warnings,
            "quality": self.quality,
            "header_info": self.header_info,
            "field_details": self.field_details,
            "needs_review": self.needs_review,
        }


class ReadableTextExtractor:
    """统一只读文本提取入口，屏蔽 Word、文本 PDF、扫描 PDF、图片的差异。"""

    def __init__(self, intelligence_service=document_intelligence):
        self.intelligence_service = intelligence_service

    def extract(
        self,
        file_content: bytes,
        filename: str = "",
        *,
        purpose: str = "general",
        max_pages: Optional[int] = None,
        use_ai: bool = True,
    ) -> Dict[str, Any]:
        ext = os.path.splitext(filename or "")[1].lower()
        warnings: List[str] = []

        if ext == ".docx":
            return self._extract_docx(file_content, filename, warnings)

        if ext == ".pdf" or file_content[:4] == b"%PDF" or ext in IMAGE_EXTENSIONS:
            return self._extract_with_intelligence(
                file_content,
                filename,
                purpose=purpose,
                max_pages=max_pages,
                use_ai=use_ai,
                warnings=warnings,
            )

        try:
            text = document_parser.extract_contract_text(file_content, filename)
            source = "legacy_text"
        except Exception as e:
            text = ""
            source = "unsupported"
            warnings.append(f"只读文本提取失败: {e}")

        return ReadableTextResult(
            text=text,
            filename=filename,
            source=source,
            warnings=warnings,
            quality={"text_length": len(text), "warning_count": len(warnings)},
        ).to_dict()

    def _extract_docx(self, file_content: bytes, filename: str, warnings: List[str]) -> Dict[str, Any]:
        try:
            extracted = document_parser.extract_contract_with_tables(file_content, filename)
            text = extracted.get("text") or ""
            tables = extracted.get("tables") or []
            return ReadableTextResult(
                text=text,
                filename=filename,
                source="docx_text",
                tables=tables,
                has_tables=bool(extracted.get("has_tables")),
                warnings=warnings,
                quality={
                    "text_length": len(text),
                    "table_count": len(tables),
                    "warning_count": len(warnings),
                },
            ).to_dict()
        except Exception as e:
            warnings.append(f"Word 文档只读文本提取失败: {e}")
            return ReadableTextResult(
                text="",
                filename=filename,
                source="docx_text",
                warnings=warnings,
                quality={"text_length": 0, "warning_count": len(warnings)},
            ).to_dict()

    def _extract_with_intelligence(
        self,
        file_content: bytes,
        filename: str,
        *,
        purpose: str,
        max_pages: Optional[int],
        use_ai: bool,
        warnings: List[str],
    ) -> Dict[str, Any]:
        effective_max_pages = max_pages or self._default_max_pages(purpose)
        try:
            context = self.intelligence_service.extract_contract_context(
                file_content,
                filename,
                header_only=(purpose == "header"),
                max_pages=effective_max_pages,
                fallback_max_pages=max(effective_max_pages, 5) if purpose == "header" else effective_max_pages,
                use_ai=use_ai,
            )
        except Exception as e:
            context = {}
            warnings.append(f"增强只读文本提取失败: {e}")

        text = context.get("text") or ""
        if not text.strip():
            try:
                text = document_parser.extract_contract_text(file_content, filename)
                warnings.append("增强解析未返回文本，已回退旧解析入口")
                fallback_source = "legacy_text"
            except Exception as e:
                warnings.append(f"旧解析回退失败: {e}")
                fallback_source = "unreadable"
        else:
            fallback_source = ""

        context_warnings = list(context.get("warnings") or [])
        merged_warnings = warnings + context_warnings
        source = fallback_source or context.get("source") or ("ocr" if context.get("is_scanned") else "text")
        quality = dict(context.get("quality") or {})
        quality.setdefault("text_length", len(text))
        quality["warning_count"] = len(merged_warnings)

        return ReadableTextResult(
            text=text,
            filename=filename,
            source=source,
            is_scanned=bool(context.get("is_scanned")),
            pages=list(context.get("pages") or []),
            warnings=merged_warnings,
            quality=quality,
            header_info=dict(context.get("header_info") or {}),
            field_details=dict(context.get("field_details") or {}),
            needs_review=bool(context.get("needs_review")),
        ).to_dict()

    def _default_max_pages(self, purpose: str) -> int:
        if purpose == "header":
            return 3
        if purpose == "audit":
            return 20
        return 10


readable_text_extractor = ReadableTextExtractor()


def extract_readable_contract_text(
    file_content: bytes,
    filename: str = "",
    *,
    purpose: str = "general",
    max_pages: Optional[int] = None,
    use_ai: bool = True,
) -> Dict[str, Any]:
    return readable_text_extractor.extract(
        file_content,
        filename,
        purpose=purpose,
        max_pages=max_pages,
        use_ai=use_ai,
    )

