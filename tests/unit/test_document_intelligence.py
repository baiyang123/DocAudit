from app.services.document_intelligence import DocumentIntelligenceService


def test_scanned_pdf_header_extraction_expands_to_fallback_pages_when_key_fields_missing(monkeypatch):
    service = DocumentIntelligenceService()

    calls = []

    monkeypatch.setattr(service, "_extract_pdf_text", lambda *args, **kwargs: ("", []))

    def fake_ocr_pages(file_content, max_pages, warnings, **kwargs):
        calls.append(max_pages)
        return [{"page": index + 1, "text": f"第{index + 1}页 OCR", "source": "ocr"} for index in range(max_pages)]

    def fake_ai(text, warnings, **kwargs):
        if "第5页" in text:
            return {
                "parties": {
                    "party_a": ["甲方公司"],
                    "party_b": ["乙方公司"],
                },
                "sign_date": "2026-02-28",
                "contract_name": {"full": "厂房定制合同"},
                "contract_numbers": ["ABC-001号"],
            }
        return {"parties": {"party_a": ["甲方公司"]}}

    monkeypatch.setattr(service, "_ocr_pdf_pages", fake_ocr_pages)
    monkeypatch.setattr(service, "_extract_header_info_with_ai", fake_ai)

    result = service.extract_contract_context(
        b"%PDF-test",
        "main.pdf",
        header_only=True,
        max_pages=3,
        fallback_max_pages=5,
    )

    assert calls == [3, 5]
    assert result["is_scanned"] is True
    assert len(result["pages"]) == 5
    assert result["header_info"]["contract_numbers"] == ["ABC-001号"]


def test_scanned_pdf_header_extraction_stops_when_initial_pages_are_enough(monkeypatch):
    service = DocumentIntelligenceService()

    calls = []

    monkeypatch.setattr(service, "_extract_pdf_text", lambda *args, **kwargs: ("", []))

    def fake_ocr_pages(file_content, max_pages, warnings, **kwargs):
        calls.append(max_pages)
        return [{"page": index + 1, "text": f"第{index + 1}页 OCR", "source": "ocr"} for index in range(max_pages)]

    monkeypatch.setattr(service, "_ocr_pdf_pages", fake_ocr_pages)
    monkeypatch.setattr(
        service,
        "_extract_header_info_with_ai",
        lambda text, warnings, **kwargs: {
            "parties": {
                "party_a": ["甲方公司"],
                "party_b": ["乙方公司"],
            },
            "sign_date": "2026-02-28",
            "contract_name": {"full": "厂房定制合同"},
            "contract_numbers": ["ABC-001号"],
        },
    )

    result = service.extract_contract_context(
        b"%PDF-test",
        "main.pdf",
        header_only=True,
        max_pages=3,
        fallback_max_pages=5,
    )

    assert calls == [3]
    assert len(result["pages"]) == 3
    assert result["header_info"]["parties"]["party_b"] == ["乙方公司"]


def test_normalize_ai_header_repairs_sales_contract_number_from_filename_and_contract_name():
    service = DocumentIntelligenceService()

    result = service._normalize_ai_header_info(
        {
            "parties": {
                "party_a": "广州联东金瀚实业有限公司",
                "party_b": "广州市伟力达机电有限公司",
            },
            "sign_date": "2020-08-31",
            "contract_name": "联东U谷-广州黄埔南湾企业港楼宇销售合同",
            "contract_number_text": "联和4-2020-021号",
            "contract_numbers": ["联和4-2020-021号"],
            "property_location": "广州市黄埔区隔墙路以东、港前路以南联东U谷招商中心",
            "area": "1322.3㎡",
        },
        filename="联东U谷-黄埔南湾企业港销售合同(1).pdf",
    )

    assert result["contract_number_text"] == "联东U谷-广州黄埔南湾企业港-销售-2020-021号"
    assert result["contract_numbers"] == ["联东U谷-广州黄埔南湾企业港-销售-2020-021号"]
    assert "contract_number" in result["_corrected_fields"]


def test_extract_contract_context_returns_field_details_and_cache(monkeypatch):
    service = DocumentIntelligenceService()

    calls = {"ocr": 0}

    monkeypatch.setattr(service, "_extract_pdf_text", lambda *args, **kwargs: ("", []))

    def fake_ocr_pages(file_content, max_pages, warnings, **kwargs):
        calls["ocr"] += 1
        return [{"page": 1, "text": "扫描 OCR 文本", "source": "ocr"}]

    monkeypatch.setattr(service, "_ocr_pdf_pages", fake_ocr_pages)
    monkeypatch.setattr(
        service,
        "_extract_header_info_with_ai",
        lambda text, warnings, **kwargs: {
            "parties": {
                "party_a": ["甲方公司"],
                "party_b": ["乙方公司"],
            },
            "sign_date": "2026-02-28",
            "contract_name": {"full": "厂房定制合同"},
            "contract_number_text": "ABC-001号",
            "contract_numbers": ["ABC-001号"],
            "evidence": "出卖人：甲方公司；买受人：乙方公司",
            "source": "deepseek_ocr_structured",
            "_corrected_fields": ["contract_number"],
        },
    )

    first = service.extract_contract_context(b"%PDF-cache", "main.pdf", header_only=True)
    second = service.extract_contract_context(b"%PDF-cache", "main.pdf", header_only=True)

    assert calls["ocr"] == 1
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True
    assert first["needs_review"] is True
    assert first["field_details"]["contract_number"]["needs_review"] is True
    assert first["field_details"]["contract_number"]["corrected"] is True
    assert first["quality"]["header_score"] == 5
