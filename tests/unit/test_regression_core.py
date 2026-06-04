from io import BytesIO

import pytest
from docx import Document
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from ai_risk_parser import parse_ai_risks
from audit_locations import attach_docx_location
from company_validator import CompanyValidator
from main import MAX_AUDIT_FILE_SIZE, read_upload_file_limited
from rules import Rule, load_rules_by_category, run_rule_audit


def make_docx(paragraphs=None, tables=None):
    doc = Document()
    for text in paragraphs or []:
        doc.add_paragraph(text)
    for rows in tables or []:
        table = doc.add_table(rows=len(rows), cols=len(rows[0]))
        for row_idx, row in enumerate(rows):
            for col_idx, value in enumerate(row):
                table.cell(row_idx, col_idx).text = value
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_upload_size_limit_rejects_oversized_file():
    payload = b"x" * (MAX_AUDIT_FILE_SIZE + 1)
    upload = UploadFile(filename="large.docx", file=BytesIO(payload))

    with pytest.raises(HTTPException) as exc:
        await read_upload_file_limited(upload, MAX_AUDIT_FILE_SIZE)

    assert exc.value.status_code == 413


def test_company_extraction_scans_later_tables_without_role_only_false_positive():
    tables = [[["说明", "非主体"]]] * 4
    tables.append([
        ["字段", "内容"],
        ["乙方（租受人）", "南京雅瑞电子科技有限公司"],
    ])
    content = make_docx(paragraphs=["普通合同正文"] * 80, tables=tables)
    doc = Document(BytesIO(content))

    parties = CompanyValidator(api_token="").extract_party_info(doc)
    names = [p["name"] for p in parties]

    assert "南京雅瑞电子科技有限公司" in names
    assert "乙方" not in names


def test_rule_audit_returns_precise_docx_location():
    clause = "承租方不得擅自转租该厂房。"
    content = make_docx(paragraphs=["第一条 普通条款", clause])
    rule = Rule(
        id="sublease",
        name="转租限制",
        pattern="不得擅自转租",
        level="中",
        description="发现转租限制条款",
        suggestion="请确认该限制是否符合业务要求",
    )

    results = run_rule_audit(clause, rules=[rule], file_content=content, filename="contract.docx")

    assert results
    assert results[0]["location"]["type"] == "paragraph"
    assert results[0]["location"]["paragraph_index"] == 1


def test_rule_audit_loads_project_rule_files_by_category():
    rules = load_rules_by_category("厂房定制类")

    assert any(rule.id == "F001" for rule in rules)

    results = run_rule_audit("本补充协议载明签约主体、原合同名称、合同编号、厂房编号、面积。", category="厂房定制类")

    assert any(result["id"] == "F001" for result in results)


def test_ai_risk_parser_and_location_attachment():
    clause = "甲方可根据管理需要随时调整岗位数量。"
    content = make_docx(paragraphs=["合同正文", clause])
    audit_text = f"""
    # 风险审核
    1. 风险来源：【高】常识 | 涉及条款：{clause}
    风险描述：单方调整权过宽。
    修改建议：明确调整边界和书面确认流程。
    # 总体审核意见
    建议修改后签署。
    """

    risks = parse_ai_risks(audit_text)
    attach_docx_location(risks[0], content, "contract.docx", "clause", "description")

    assert risks[0]["level"] == "高"
    assert risks[0]["location"]["type"] == "paragraph"
    assert risks[0]["location"]["paragraph_index"] == 1
