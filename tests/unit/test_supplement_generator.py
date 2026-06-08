import sys
import json
from docx import Document
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import app.services.supplement_generator as generator_module
from app.services.supplement_generator import supplement_generator


def make_docx_bytes(paragraphs):
    from io import BytesIO

    doc = Document()
    for paragraph in paragraphs:
        doc.add_paragraph(paragraph)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def extract_generated_text(result):
    from io import BytesIO

    doc = Document(BytesIO(result["content"]))
    return "\n".join(para.text for para in doc.paragraphs if para.text.strip())


def test_generation_without_main_contract_uses_plain_clause_blocks():
    result = supplement_generator.generate(
        requirement_text="原合同第一条约定：旧内容。现经双方一致同意变更为：第一 测试，第二 测试"
    )

    text = extract_generated_text(result)

    assert "一、第一 测试，第二 测试" in text
    assert "一、原合同第" not in text
    assert "现经双方一致同意变更为" not in text
    assert "\n二、除本补充协议约定的事项外" in text
    assert "二、  /" not in text
    assert " / " not in text


def test_generation_unstructured_requirement_becomes_first_dynamic_clause():
    result = supplement_generator.generate(requirement_text="第一 测试，第二 测试")

    text = extract_generated_text(result)

    assert "一、第一 测试，第二 测试" in text
    assert "原合同第" not in text
    assert " / " not in text


def test_generation_references_original_clause_only_when_main_contains_it():
    main_contract = make_docx_bytes(["第一条 旧内容"])

    result = supplement_generator.generate(
        requirement_text="原合同第一条约定：旧内容。现经双方一致同意变更为：新内容",
        main_contract_content=main_contract,
        main_contract_filename="main.docx",
    )

    text = extract_generated_text(result)

    assert "一、原合同第一条约定：旧内容" in text
    assert "现经双方一致同意变更为：新内容" in text
    assert "二、除本补充协议约定的事项外" in text


def test_generation_uses_ai_structured_clause_collection(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({
                                "reason": "业务安排调整",
                                "subject": "测试事项",
                                "clauses": [
                                    {
                                        "type": "supplement",
                                        "clause_number": "",
                                        "original_clause": "",
                                        "changed_clause": "第一项测试内容。",
                                        "extra_clause": "",
                                    },
                                    {
                                        "type": "supplement",
                                        "clause_number": "",
                                        "original_clause": "",
                                        "changed_clause": "第二项测试内容。",
                                        "extra_clause": "",
                                    },
                                ],
                            }, ensure_ascii=False)
                        }
                    }
                ]
            }

    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(generator_module.requests, "post", lambda *args, **kwargs: FakeResponse())

    result = supplement_generator.generate(requirement_text="第一 测试，第二 测试")
    text = extract_generated_text(result)

    assert "现因业务安排调整，申请就测试事项作出补充约定。" in text
    assert "一、第一项测试内容" in text
    assert "二、第二项测试内容" in text
    assert "三、除本补充协议约定的事项外" in text


def test_generation_prefers_enhanced_scanned_main_contract_header(monkeypatch):
    main_contract = make_docx_bytes(["OCR 质量较差，规则无法稳定抽取"])

    monkeypatch.setattr(
        "app.services.document_intelligence.document_intelligence.extract_contract_context",
        lambda *args, **kwargs: {
            "text": "OCR 质量较差，规则无法稳定抽取",
            "is_scanned": True,
            "warnings": [],
            "header_info": {
                "parties": {
                    "party_a": ["增强甲方公司"],
                    "party_b": ["增强乙方公司"],
                },
                "sign_date": "2026-02-28",
                "contract_name": {"full": "增强厂房定制合同"},
                "contract_number_text": "SCAN-001号",
                "contract_numbers": ["SCAN-001号"],
                "property_location": "1号楼101",
                "area": "1200㎡",
            },
            "fields": {
                "parties": {
                    "party_a": ["增强甲方公司"],
                    "party_b": ["增强乙方公司"],
                },
                "sign_date": "2026-02-28",
            },
            "field_details": {
                "party_a": {
                    "value": "增强甲方公司",
                    "source": "deepseek_ocr_structured",
                    "evidence": "甲方：增强甲方公司",
                    "confidence": "中",
                    "needs_review": True,
                    "corrected": False,
                }
            },
            "needs_review": True,
            "quality": {"header_score": 5, "needs_review": True},
        },
    )

    result = supplement_generator.generate(
        requirement_text="补充约定测试事项。",
        main_contract_content=main_contract,
        main_contract_filename="main.pdf",
    )

    text = extract_generated_text(result)

    assert "甲方：增强甲方公司" in text
    assert "乙方：增强乙方公司" in text
    assert "双方于2026-02-28签定编号为SCAN-001号的增强厂房定制合同" in text
    assert result["source_summary"]["main_contract_scanned"] is True
    assert result["main_contract_needs_review"] is True
    assert result["main_contract_field_details"]["party_a"]["value"] == "增强甲方公司"
    assert result["main_contract_quality"]["header_score"] == 5
