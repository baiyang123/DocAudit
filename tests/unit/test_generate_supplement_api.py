import base64
import asyncio
import sys
from io import BytesIO
from pathlib import Path

import httpx
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import app.main as main_module


def make_docx_bytes(paragraphs):
    doc = Document()
    for paragraph in paragraphs:
        doc.add_paragraph(paragraph)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_generate_supplement_api_returns_main_contract_recognition(monkeypatch):
    content = make_docx_bytes(["generated supplement"])

    def fake_generate(**kwargs):
        assert kwargs["requirement_text"] == "change payment"
        assert kwargs["main_contract_content"]
        assert kwargs["main_contract_filename"] == "main.pdf"
        return {
            "content": content,
            "filename": "supplement.docx",
            "filled_fields": ["party_a"],
            "missing_fields": [],
            "generated_clauses": ["clause"],
            "main_contract_fields": {"contract_number": "SCAN-001"},
            "main_contract_field_details": {
                "party_a": {
                    "value": "Main Party A",
                    "source": "deepseek_ocr_structured",
                    "confidence": "medium",
                    "needs_review": True,
                    "corrected": False,
                },
                "contract_number": {
                    "value": "SCAN-001",
                    "source": "deepseek_ocr_structured",
                    "confidence": "medium",
                    "needs_review": True,
                    "corrected": True,
                },
            },
            "main_contract_needs_review": True,
            "main_contract_quality": {
                "is_scanned": True,
                "header_score": 5,
                "page_count": 3,
                "missing_required_fields": [],
            },
            "source_summary": {
                "has_requirement": True,
                "has_main_contract": True,
                "has_draft": False,
                "main_contract_scanned": True,
                "main_contract_warnings": [],
                "main_contract_cache_hit": False,
            },
        }

    class FakePreview:
        def to_html(self, *_args, **_kwargs):
            return "<p>preview</p>"

    monkeypatch.setattr(main_module.supplement_generator, "generate", fake_generate)
    monkeypatch.setattr(main_module.document_editor, "save_temp_file", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(main_module, "DocxPreview", lambda: FakePreview())

    async def post_request():
        transport = httpx.ASGITransport(app=main_module.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.post(
                "/api/generate/supplement",
                data={"requirement": "change payment"},
                files={"main_contract": ("main.pdf", b"%PDF-1.4\nscan", "application/pdf")},
            )

    response = asyncio.run(post_request())

    assert response.status_code == 200
    payload = response.json()

    assert payload["success"] is True
    assert payload["filename"] == "supplement.docx"
    assert base64.b64decode(payload["file_base64"]) == content
    assert payload["main_contract_needs_review"] is True
    assert payload["main_contract_field_details"]["party_a"]["value"] == "Main Party A"
    assert payload["main_contract_field_details"]["contract_number"]["corrected"] is True
    assert payload["main_contract_quality"]["header_score"] == 5
    assert payload["main_contract_quality"]["is_scanned"] is True
    assert payload["source_summary"]["main_contract_scanned"] is True
