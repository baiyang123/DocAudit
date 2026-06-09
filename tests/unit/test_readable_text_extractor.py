from io import BytesIO

from docx import Document

from app.services import readable_text_extractor as extractor_module
from app.services.readable_text_extractor import ReadableTextExtractor


def make_docx_bytes():
    doc = Document()
    doc.add_paragraph("合同标题")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "甲方"
    table.cell(0, 1).text = "联东公司"
    table.cell(1, 0).text = "乙方"
    table.cell(1, 1).text = "客户公司"
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


class FakeIntelligenceService:
    def __init__(self, context):
        self.context = context
        self.calls = []

    def extract_contract_context(self, *args, **kwargs):
        self.calls.append({"args": args, "kwargs": kwargs})
        return self.context


def test_readable_text_extractor_preserves_docx_text_and_tables():
    extractor = ReadableTextExtractor()

    result = extractor.extract(make_docx_bytes(), "contract.docx")

    assert result["source"] == "docx_text"
    assert result["is_scanned"] is False
    assert "合同标题" in result["text"]
    assert result["has_tables"] is True
    assert result["tables"][0]["rows"] == 2
    assert result["quality"]["table_count"] == 1


def test_readable_text_extractor_uses_intelligence_for_scanned_pdf():
    service = FakeIntelligenceService({
        "text": "OCR 后的合同文本",
        "source": "ocr_deepseek",
        "is_scanned": True,
        "pages": [{"page": 1, "text": "OCR 后的合同文本", "source": "ocr"}],
        "warnings": ["OCR 低置信度"],
        "quality": {"text_length": 8},
        "header_info": {"parties": {"party_a": ["甲方公司"]}},
        "field_details": {"party_a": {"value": "甲方公司"}},
        "needs_review": True,
    })
    extractor = ReadableTextExtractor(service)

    result = extractor.extract(b"%PDF-scan", "main.pdf", purpose="header")

    assert service.calls[0]["kwargs"]["header_only"] is True
    assert service.calls[0]["kwargs"]["max_pages"] == 3
    assert service.calls[0]["kwargs"]["fallback_max_pages"] == 5
    assert result["source"] == "ocr_deepseek"
    assert result["is_scanned"] is True
    assert result["text"] == "OCR 后的合同文本"
    assert result["header_info"]["parties"]["party_a"] == ["甲方公司"]
    assert result["needs_review"] is True
    assert result["quality"]["warning_count"] == 1


def test_readable_text_extractor_limits_scanned_audit_pages():
    service = FakeIntelligenceService({
        "text": "扫描全文",
        "source": "ocr",
        "is_scanned": True,
        "warnings": [],
        "quality": {},
    })
    extractor = ReadableTextExtractor(service)

    result = extractor.extract(b"%PDF-scan", "audit.pdf", purpose="audit")

    assert service.calls[0]["kwargs"]["header_only"] is False
    assert service.calls[0]["kwargs"]["max_pages"] == 20
    assert result["quality"]["text_length"] == len("扫描全文")


def test_readable_text_extractor_falls_back_to_legacy_parser(monkeypatch):
    service = FakeIntelligenceService({
        "text": "",
        "source": "ocr",
        "is_scanned": True,
        "warnings": ["增强解析无文本"],
        "quality": {},
    })
    extractor = ReadableTextExtractor(service)

    monkeypatch.setattr(
        extractor_module.document_parser,
        "extract_contract_text",
        lambda *_args, **_kwargs: "旧解析文本",
    )

    result = extractor.extract(b"%PDF-empty", "empty.pdf")

    assert result["source"] == "legacy_text"
    assert result["text"] == "旧解析文本"
    assert result["is_scanned"] is True
    assert "增强解析未返回文本，已回退旧解析入口" in result["warnings"]
    assert "增强解析无文本" in result["warnings"]

