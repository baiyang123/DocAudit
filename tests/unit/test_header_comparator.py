from io import BytesIO

from docx import Document

from app.parsers.header_comparator import compare_headers, header_comparator


def make_docx(paragraphs):
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_header_comparator_matches_core_reference_fields():
    supplement = make_docx([
        "补充协议",
        "甲方：江门联东金邑实业有限公司",
        "乙方：江苏新中天塑业有限公司",
        "鉴于：甲、乙双方于2026年02月28日签订了《【联东U谷-江门鹤山国际企业港】厂房定制合同》（合同编号：ABC-2026-001、002号）及其附件。",
        "除本补充协议约定的事项外，甲乙双方的权利义务均按原合同执行。",
        "本补充协议为原合同的组成部分，与原合同有冲突之处，适用本补充协议的约定。",
        "本补充协议自甲乙双方盖章之日起生效，一式伍份，具有同等法律效力。",
    ])
    main = make_docx([
        "合同编号：ABC-2026-001、002号",
        "【联东U谷-江门鹤山国际企业港】厂房定制合同",
        "甲方：江门联东金邑实业有限公司",
        "乙方：江苏新中天塑业有限公司",
        "签订日期：2026年2月28日",
    ])

    result = compare_headers(supplement, "supplement.docx", main, "main.docx")

    assert result["summary"] == {"total": 6, "matched": 6, "mismatched": 0}
    assert {item["field_key"] for item in result["items"]} == {
        "party_a",
        "party_b",
        "sign_date",
        "contract_name",
        "contract_number",
        "fixed_clauses",
    }


def test_header_comparator_extracts_no_hao_contract_number_and_does_not_trigger_location():
    content = make_docx([
        "厂房租赁合同之补充协议",
        "甲方（出租人）：南京粤浦金润智能科技发展有限公司",
        "乙方（租受人）：南京雅瑞电子科技有限公司",
        "鉴于甲乙双方于2026年5月25日签订的编号为粤浦南京滨江集集群法拍项目场地租赁-2026-01的厂房租赁合同（以下简称“原合同”）。",
        "本补充协议为原合同的组成部分与原合同及相关附件有冲突之处，适用本补充协议的约定，本补充协议未约定的，双方仍按照原合同约定执行。",
        "本补充协议自甲、乙方签字或盖章之日起生效，一式肆份，具有同等法律效力。",
    ])

    text = header_comparator.extract_text(content, "supplement.docx")
    info = header_comparator.extract_supplement_info(text)

    assert info["parties"]["party_a"] == ["南京粤浦金润智能科技发展有限公司"]
    assert info["parties"]["party_b"] == ["南京雅瑞电子科技有限公司"]
    assert info["sign_date"] == "2026-05-25"
    assert info["contract_name"]["full"] == "厂房租赁合同"
    assert info["contract_numbers"] == ["粤浦南京滨江集集群法拍项目场地租赁-2026-01号"]
    assert info["references_property_location"] is False
    assert info["references_area"] is False


def test_header_comparator_expands_multiple_contract_numbers_without_area_false_positive():
    content = make_docx([
        "补充协议",
        "甲方：江门联东金邑实业有限公司",
        "乙方：江苏新中天塑业有限公司",
        "鉴于：甲、乙双方于2026年02月28日签订了《【联东U谷-江门鹤山国际企业港】厂房定制合同》（合同编号：U 谷-江门鹤山工业城项目（金邑）-销售--2026-002、003、004号）及其附件。",
        "物业服务收费价格为1.62元/平方米·月(建筑面积)。",
    ])

    text = header_comparator.extract_text(content, "supplement.docx")
    info = header_comparator.extract_supplement_info(text)

    assert info["contract_numbers"] == [
        "U谷-江门鹤山工业城项目(金邑)-销售--2026-002号",
        "U谷-江门鹤山工业城项目(金邑)-销售--2026-003号",
        "U谷-江门鹤山工业城项目(金邑)-销售--2026-004号",
    ]
    assert info["references_area"] is False


def test_header_comparator_prefers_enhanced_scanned_main_contract_header(monkeypatch):
    supplement = make_docx([
        "补充协议",
        "甲方：增强甲方公司",
        "乙方：增强乙方公司",
        "鉴于：甲、乙双方于2026年02月28日签订了《增强厂房定制合同》（合同编号：SCAN-001号）及其附件。",
        "除本补充协议约定的事项外，甲乙双方的权利义务均按原合同执行。",
        "本补充协议为原合同的组成部分，与原合同有冲突之处，适用本补充协议的约定。",
        "本补充协议自甲乙双方盖章之日起生效，一式伍份，具有同等法律效力。",
    ])
    main = make_docx(["OCR 质量较差，规则无法稳定抽取"])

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
            },
        },
    )

    result = compare_headers(supplement, "supplement.docx", main, "main.pdf")

    assert result["summary"] == {"total": 6, "matched": 6, "mismatched": 0}
