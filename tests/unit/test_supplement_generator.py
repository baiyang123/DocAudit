import sys
import json
from docx import Document
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import app.services.supplement_generator as generator_module
from app.core.rules import run_rule_audit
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

    assert "现因业务安排调整" not in text
    assert "一、第一项测试内容" in text
    assert "二、第二项测试内容" in text
    assert "三、除本补充协议约定的事项外" in text


def test_generation_omits_change_statement_without_specific_reason(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "reason": "双方协商一致",
                            "subject": "场地占用",
                            "clauses": [{
                                "type": "supplement",
                                "changed_clause": "乙方申请占用厂房周边场地。",
                            }],
                        }, ensure_ascii=False)
                    }
                }]
            }

    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(generator_module.requests, "post", lambda *args, **kwargs: FakeResponse())
    monkeypatch.setattr(
        generator_module,
        "infer_rule_category",
        lambda *args, **kwargs: {"category": None, "confidence": 0, "reasons": []},
    )

    result = supplement_generator.generate(requirement_text="客户要求占用厂房周边的场地")
    text = extract_generated_text(result)

    assert "现因双方协商一致" not in text
    assert "现乙方申请占用厂房周边场地，双方就相关事项作出如下补充约定。" in text
    assert "申请就场地占用作出补充约定" not in text
    assert "一、乙方申请占用厂房周边场地" in text
    assert "甲方书面确认" in text
    assert "乙方自行承担并赔偿甲方" in text


def test_generation_uses_generic_original_contract_statement_when_subject_not_in_main(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "reason": "客户经营需要",
                            "subject": "场地占用",
                            "clauses": [{
                                "type": "supplement",
                                "changed_clause": "乙方申请占用厂房周边场地。",
                            }],
                        }, ensure_ascii=False)
                    }
                }]
            }

    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(generator_module.requests, "post", lambda *args, **kwargs: FakeResponse())
    monkeypatch.setattr(
        generator_module,
        "infer_rule_category",
        lambda *args, **kwargs: {"category": None, "confidence": 0, "reasons": []},
    )

    result = supplement_generator.generate(
        requirement_text="因客户经营需要，客户要求占用厂房周边的场地",
        main_contract_content=make_docx_bytes(["第一条 租赁物交付"]),
        main_contract_filename="main.docx",
    )
    text = extract_generated_text(result)

    assert "现因客户经营需要，申请就原合同作出变更。" in text
    assert "申请就原合同约定的场地占用作出变更" not in text


def test_generation_uses_specific_subject_when_main_confirms_it(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "reason": "客户经营需要",
                            "subject": "场地占用",
                            "clauses": [{
                                "type": "modify",
                                "reference_confirmed": True,
                                "original_clause": "场地占用需经甲方同意",
                                "changed_clause": "乙方申请占用厂房周边场地。",
                            }],
                        }, ensure_ascii=False)
                    }
                }]
            }

    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(generator_module.requests, "post", lambda *args, **kwargs: FakeResponse())
    monkeypatch.setattr(
        generator_module,
        "infer_rule_category",
        lambda *args, **kwargs: {"category": None, "confidence": 0, "reasons": []},
    )

    result = supplement_generator.generate(
        requirement_text="因客户经营需要，客户要求占用厂房周边的场地",
        main_contract_content=make_docx_bytes(["第十条 场地占用需经甲方同意"]),
        main_contract_filename="main.docx",
    )
    text = extract_generated_text(result)

    assert "现因客户经营需要，申请就原合同约定的场地占用作出变更。" in text


def test_generation_uses_matched_rule_reference_text_without_ai_rewrite(monkeypatch):
    reference_text = "规则参考原文【】。不得改写。"

    monkeypatch.setattr(
        generator_module,
        "infer_rule_category",
        lambda *args, **kwargs: {"category": "租赁类", "confidence": 0.92, "reasons": []},
    )
    monkeypatch.setattr(
        generator_module,
        "run_rule_audit",
        lambda *args, **kwargs: [{
            "id": "R001",
            "name": "测试规则",
            "matched_content": "测试",
            "reference_text": reference_text,
            "suggestion": "AI 不应使用这段建议",
            "reference_placeholders": ["【】"],
        }],
    )

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "reason": "业务安排调整",
                            "subject": "测试事项",
                            "clauses": [{
                                "type": "supplement",
                                "changed_clause": "AI 改写后的条款，不能进入最终文档。",
                            }],
                        }, ensure_ascii=False)
                    }
                }]
            }

    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(generator_module.requests, "post", lambda *args, **kwargs: FakeResponse())

    result = supplement_generator.generate(requirement_text="测试规则")
    text = extract_generated_text(result)

    assert f"一、{reference_text}" in text
    assert "AI 改写后的条款" not in text
    assert "甲方书面确认" not in text
    assert result["source_summary"]["rule_generation"]["matched_rule_count"] == 1
    assert result["source_summary"]["rule_generation"]["matched_rules"][0]["source_field"] == "reference_text"


def test_generation_uses_matched_rule_suggestion_when_reference_text_missing(monkeypatch):
    suggestion = "规则建议原文【2】倍。"

    monkeypatch.setattr(
        generator_module,
        "infer_rule_category",
        lambda *args, **kwargs: {"category": "租赁类", "confidence": 0.92, "reasons": []},
    )
    monkeypatch.setattr(
        generator_module,
        "run_rule_audit",
        lambda *args, **kwargs: [{
            "id": "R002",
            "name": "无参考文本规则",
            "matched_content": "占用费",
            "reference_text": "",
            "suggestion": suggestion,
            "reference_placeholders": ["【2】"],
            "rule_category": "租赁类",
        }],
    )
    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "")

    result = supplement_generator.generate(requirement_text="逾期腾退占用费")
    text = extract_generated_text(result)

    assert f"一、{suggestion}" in text
    assert result["source_summary"]["rule_generation"]["matched_rules"][0]["source_field"] == "suggestion"


def test_generation_skips_general_rule_suggestion_when_reference_text_missing(monkeypatch):
    suggestion = "通用规则建议不应作为生成条款。"

    monkeypatch.setattr(
        generator_module,
        "infer_rule_category",
        lambda *args, **kwargs: {"category": "租赁类", "confidence": 0.92, "reasons": []},
    )
    monkeypatch.setattr(
        generator_module,
        "run_rule_audit",
        lambda *args, **kwargs: [{
            "id": "GEN002",
            "name": "一般性审核要点",
            "matched_content": "签约主体",
            "reference_text": "",
            "suggestion": suggestion,
            "reference_placeholders": [],
            "rule_category": "通用",
        }],
    )
    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "")

    result = supplement_generator.generate(requirement_text="签约主体、原合同名称、合同编号")
    text = extract_generated_text(result)

    assert suggestion not in text
    assert "一、签约主体、原合同名称、合同编号" in text
    assert result["source_summary"]["rule_generation"]["matched_rule_count"] == 0


def test_generation_skips_rule_reference_when_category_confidence_low(monkeypatch):
    monkeypatch.setattr(
        generator_module,
        "infer_rule_category",
        lambda *args, **kwargs: {"category": "租赁类", "confidence": 0.62, "reasons": ["命中规则关键词"]},
    )
    monkeypatch.setattr(generator_module, "run_rule_audit", lambda *args, **kwargs: [])
    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "")

    result = supplement_generator.generate(requirement_text="客户要求占用厂房周边的场地")
    text = extract_generated_text(result)
    rule_generation = result["source_summary"]["rule_generation"]

    assert "客户要求占用厂房周边的场地" in text
    assert "甲方书面确认" in text
    assert rule_generation["category"] == "租赁类"
    assert rule_generation["confidence"] == 0.62
    assert rule_generation["status"] == "low_confidence"
    assert rule_generation["matched_rule_count"] == 0
    assert "未能稳定识别" in rule_generation["message"]


def test_generation_uses_rule_reference_when_low_confidence_category_has_explicit_match(monkeypatch):
    monkeypatch.setattr(generator_module, "DEEPSEEK_API_KEY", "")

    result = supplement_generator.generate(requirement_text="客户要求占用厂房周边的场地")
    text = extract_generated_text(result)
    rule_generation = result["source_summary"]["rule_generation"]

    assert "甲方同意乙方使用厂房东侧齐平处不超过【】平的空地自行使用" in text
    assert "甲方书面确认" not in text
    assert rule_generation["category"] == "厂房定制类"
    assert rule_generation["confidence"] == 0.48
    assert rule_generation["status"] == "matched_low_confidence"
    assert rule_generation["matched_rule_count"] == 1
    assert rule_generation["matched_rules"][0]["name"] == "场地占用"
    audit_rule_names = [item["name"] for item in run_rule_audit(text, category="厂房定制类")]
    assert "场地占用" in audit_rule_names
    assert "自行改造" not in audit_rule_names


def test_self_modification_pattern_requires_explicit_modification_intent():
    text = "客户要求对厂房内部进行自行改造，需提交施工图纸并报批报建"
    audit_rule_names = [item["name"] for item in run_rule_audit(text, category="厂房定制类")]

    assert "自行改造" in audit_rule_names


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
