import os
import re
from io import BytesIO
from typing import Any, Dict, List, Optional

from docx import Document

from app.parsers.header_comparator import header_comparator


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_TEMPLATE_PATH = os.path.join(BASE_DIR, "templates", "generation_templates", "补充协议模板.docx")


class SupplementGenerator:
    """Generate a standard supplement agreement from free text, draft, and optional main contract."""

    def __init__(self, template_path: str = DEFAULT_TEMPLATE_PATH):
        self.template_path = template_path

    def generate(
        self,
        requirement_text: str = "",
        main_contract_content: Optional[bytes] = None,
        main_contract_filename: str = "",
        draft_content: Optional[bytes] = None,
        draft_filename: str = "",
    ) -> Dict[str, Any]:
        if not os.path.exists(self.template_path):
            raise FileNotFoundError(f"补充协议生成模板不存在: {self.template_path}")

        doc = Document(self.template_path)
        draft_text = self._extract_optional_text(draft_content, draft_filename)
        main_text = self._extract_optional_text(main_contract_content, main_contract_filename)

        main_info = header_comparator.extract_main_info(main_text) if main_text else {}
        draft_info = header_comparator.extract_supplement_info(draft_text) if draft_text else {}
        clause_info = self._extract_clause_info(requirement_text, draft_text)

        fields = self._build_fields(main_info, draft_info)
        self._apply_fields(doc, fields, clause_info)

        output = BytesIO()
        doc.save(output)
        content = output.getvalue()

        filled_fields = [name for name, value in fields.items() if value]
        missing_fields = [name for name, value in fields.items() if not value]
        if not clause_info.get("original_clause"):
            missing_fields.append("原合同条款")
        if not clause_info.get("changed_clause"):
            missing_fields.append("变更后条款")

        return {
            "content": content,
            "filename": "补充协议-生成.docx",
            "filled_fields": filled_fields,
            "missing_fields": self._dedupe(missing_fields),
            "generated_clauses": self._generated_clause_names(clause_info),
            "source_summary": {
                "has_requirement": bool((requirement_text or "").strip()),
                "has_main_contract": bool(main_contract_content),
                "has_draft": bool(draft_content),
            },
        }

    def _extract_optional_text(self, content: Optional[bytes], filename: str) -> str:
        if not content:
            return ""
        return header_comparator.extract_text(content, filename or "")

    def _build_fields(self, main_info: Dict[str, Any], draft_info: Dict[str, Any]) -> Dict[str, str]:
        main_parties = main_info.get("parties", {}) if main_info else {}
        draft_parties = draft_info.get("parties", {}) if draft_info else {}

        contract_name = self._display_contract_name(main_info.get("contract_name")) or self._display_contract_name(draft_info.get("contract_name"))
        contract_numbers = main_info.get("contract_numbers") or draft_info.get("contract_numbers") or []

        return {
            "甲方": self._first(main_parties.get("party_a")) or self._first(draft_parties.get("party_a")),
            "乙方": self._first(main_parties.get("party_b")) or self._first(draft_parties.get("party_b")),
            "原合同签订日期": main_info.get("sign_date") or draft_info.get("sign_date") or "",
            "合同编号": "、".join(contract_numbers),
            "原合同名称": contract_name,
            "房产位置": main_info.get("property_location") or draft_info.get("property_location") or "",
            "签约面积": main_info.get("area") or draft_info.get("area") or "",
        }

    def _apply_fields(self, doc: Document, fields: Dict[str, str], clause_info: Dict[str, str]) -> None:
        for para in doc.paragraphs:
            text = para.text
            if text.startswith("甲方："):
                self._set_paragraph_text(para, f"甲方：{fields['甲方']}")
            elif text.startswith("乙方："):
                self._set_paragraph_text(para, f"乙方：{fields['乙方']}")
            elif text.startswith("鉴于"):
                self._set_paragraph_text(
                    para,
                    "鉴于双方于{date}签定编号为{number}的{contract_name}合同（下称“原合同”），"
                    "房产位置为{location}，签约面积为{area}平方米。 ".format(
                        date=fields["原合同签订日期"],
                        number=fields["合同编号"],
                        contract_name=self._strip_contract_suffix(fields["原合同名称"]),
                        location=fields["房产位置"],
                        area=self._strip_area_unit(fields["签约面积"]),
                    )
                )
            elif text.startswith("现因"):
                self._set_paragraph_text(
                    para,
                    f"现因{clause_info.get('reason', '')}，申请就原合同约定的{clause_info.get('subject', '')}作出变更。"
                )
            elif text.startswith("一、原合同第"):
                self._set_paragraph_text(
                    para,
                    f"一、原合同第{clause_info.get('clause_number', '')}约定：{clause_info.get('original_clause', '')}"
                )
            elif text.startswith("现经双方一致同意变更为"):
                self._set_paragraph_text(
                    para,
                    f"现经双方一致同意变更为：{clause_info.get('changed_clause', '')}"
                )
            elif text.startswith("二、"):
                extra = clause_info.get("extra_clause", "").strip()
                self._set_paragraph_text(para, f"二、{extra if extra else ' / '}")

    def _extract_clause_info(self, requirement_text: str, draft_text: str) -> Dict[str, str]:
        draft_info = self._extract_clause_info_from_single_text(draft_text)
        requirement_info = self._extract_clause_info_from_single_text(requirement_text)

        result = {}
        for key in ["reason", "subject", "clause_number", "original_clause", "changed_clause", "extra_clause"]:
            draft_value = draft_info.get(key, "")
            result[key] = draft_value if self._is_meaningful_clause_value(draft_value) else requirement_info.get(key, "")

        if not result.get("changed_clause") and requirement_text.strip():
            result["changed_clause"] = requirement_text.strip()

        return result

    def _extract_clause_info_from_single_text(self, source: str) -> Dict[str, str]:
        normalized = self._normalize_lines(source)

        original_clause = self._extract_after_label(normalized, [
            "原合同约定", "原条款", "原合同第", "原约定", "修改前",
        ])
        if not original_clause:
            original_clause = self._extract_original_from_sentence(normalized)
        changed_clause = self._extract_after_label(normalized, [
            "变更为", "修改为", "调整为", "改为", "变更后", "修改后",
        ])
        if not changed_clause:
            changed_clause = self._extract_changed_from_sentence(normalized)
        reason = self._extract_reason(normalized)
        subject = self._extract_subject(normalized, original_clause, changed_clause)
        clause_number = self._extract_clause_number(normalized)
        extra_clause = self._extract_extra_clause(normalized, original_clause, changed_clause)

        return {
            "reason": reason,
            "subject": subject,
            "clause_number": clause_number,
            "original_clause": original_clause,
            "changed_clause": changed_clause,
            "extra_clause": extra_clause,
        }

    def _is_meaningful_clause_value(self, value: str) -> bool:
        compact = re.sub(r"[\s/]+", "", value or "")
        if len(compact) < 2:
            return False
        placeholder_tokens = ["作出变更", "二、", "约定：", "现经双方一致同意变更为"]
        if any(token in value for token in placeholder_tokens) and not re.search(r"\d{4}|付款|交付|租金|物业费|解除|违约|保证金|期限", value):
            return False
        return True

    def _extract_after_label(self, text: str, labels: List[str]) -> str:
        for label in labels:
            if label == "原合同第":
                pattern = r"原合同第\s*.*?约定[：:\s]*(.+?)(?=\n|$|现经双方|变更为|修改为|调整为|改为|变更后|修改后)"
            else:
                pattern = rf"{re.escape(label)}[：:\s]*(.+?)(?=\n|$|现经双方|变更为|修改为|调整为|改为|变更后|修改后|原条款|原合同约定)"
            match = re.search(pattern, text)
            if match:
                value = self._clean_clause(match.group(1))
                if value:
                    return value
        return ""

    def _extract_original_from_sentence(self, text: str) -> str:
        patterns = [
            r"原合同[^，。,；;\n]{0,20}?约定(?:为|：|:)?\s*(.+?)(?=，|,|。|；|;|现|调整|变更|修改|改为|$)",
            r"原(?:付款|交付|租金|物业费|面积|期限|违约金|保证金)[^，。,；;\n]{0,20}?(?:为|：|:)\s*(.+?)(?=，|,|。|；|;|现|调整|变更|修改|改为|$)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return self._clean_clause(match.group(1))
        return ""

    def _extract_changed_from_sentence(self, text: str) -> str:
        patterns = [
            r"(?:现|拟)?(?:调整|变更|修改|改)(?:为|至|到|成|：|:)\s*(.+?)(?=。|；|;|\n|$)",
            r"(?:延期|延长)(?:至|到)\s*(.+?)(?=。|；|;|\n|$)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return self._clean_clause(match.group(1))
        return ""

    def _extract_reason(self, text: str) -> str:
        patterns = [
            r"现因(.+?)(?:，|,|。|申请|就原合同)",
            r"因(.+?)(?:，|,|。|需要|需)",
            r"原因[：:]\s*(.+?)(?:\n|$)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return self._clean_clause(match.group(1))
        return ""

    def _extract_subject(self, text: str, original_clause: str, changed_clause: str) -> str:
        match = re.search(r"就原合同约定的(.+?)作出变更", text)
        if match:
            return self._clean_clause(match.group(1))
        for keyword in ["付款", "交付", "租金", "物业费", "面积", "房产", "解除", "违约金", "保证金", "期限"]:
            if keyword in text or keyword in original_clause or keyword in changed_clause:
                return f"{keyword}相关条款"
        return ""

    def _extract_clause_number(self, text: str) -> str:
        match = re.search(r"原合同第\s*(.+?)\s*约定", text)
        if match:
            return self._clean_clause(match.group(1))
        return ""

    def _extract_extra_clause(self, text: str, original_clause: str, changed_clause: str) -> str:
        match = re.search(r"(?:另|另外|新增|补充约定)[：:\s]*(.+?)(?:\n|$)", text)
        if match:
            return self._clean_clause(match.group(1))
        return ""

    def _normalize_lines(self, value: str) -> str:
        lines = [line.strip() for line in (value or "").splitlines()]
        return "\n".join(line for line in lines if line)

    def _clean_clause(self, value: str) -> str:
        value = re.sub(r"^[：:，,。；;\s]+|[：:，,。；;\s]+$", "", value or "")
        return value.strip()

    def _set_paragraph_text(self, para, text: str) -> None:
        if not para.runs:
            para.add_run(text)
            return
        para.runs[0].text = text
        for run in para.runs[1:]:
            run.text = ""

    def _display_contract_name(self, value: Any) -> str:
        if isinstance(value, dict):
            return value.get("full", "")
        return value or ""

    def _strip_contract_suffix(self, value: str) -> str:
        return re.sub(r"合同$", "", value or "")

    def _strip_area_unit(self, value: str) -> str:
        match = re.search(r"\d+(?:\.\d+)?", value or "")
        return match.group(0) if match else ""

    def _first(self, values: Optional[List[str]]) -> str:
        return values[0] if values else ""

    def _dedupe(self, values: List[str]) -> List[str]:
        result = []
        seen = set()
        for value in values:
            if value and value not in seen:
                seen.add(value)
                result.append(value)
        return result

    def _generated_clause_names(self, clause_info: Dict[str, str]) -> List[str]:
        names = []
        if clause_info.get("original_clause") or clause_info.get("changed_clause"):
            names.append("第一条")
        if clause_info.get("extra_clause"):
            names.append("第二条")
        return names


supplement_generator = SupplementGenerator()
