import os
import re
import json
from io import BytesIO
from typing import Any, Dict, List, Optional

import requests
from docx import Document

from app.config.settings import DEEPSEEK_API_KEY, DEEPSEEK_API_URL
from app.core.rules import infer_rule_category, run_rule_audit
from app.parsers.header_comparator import header_comparator


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_TEMPLATE_PATH = os.path.join(BASE_DIR, "templates", "generation_templates", "补充协议模板.docx")
GENERATION_RULE_CONFIDENCE_THRESHOLD = 0.78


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
        main_context = self._extract_main_contract_context(main_contract_content, main_contract_filename)
        main_text = main_context.get("text", "")
        template_text = self._extract_template_text(doc)

        main_info = (
            header_comparator.extract_main_info(
                main_text,
                apply_ai_fallback=not bool(main_context.get("is_scanned") and main_context.get("header_info")),
            )
            if main_text
            else {}
        )
        main_info = header_comparator._merge_enhanced_header_info(
            main_info,
            main_context.get("header_info") or {},
            prefer_enhanced=bool(main_context.get("is_scanned")),
        )
        draft_info = header_comparator.extract_supplement_info(draft_text) if draft_text else {}
        rule_generation_context = self._build_rule_generation_context(
            requirement_text=requirement_text,
            draft_text=draft_text,
            main_text=main_text,
            filename=draft_filename or main_contract_filename,
        )
        ai_generation_info = self._extract_generation_info_with_ai(
            requirement_text=requirement_text,
            draft_text=draft_text,
            main_text=main_text,
            template_text=template_text,
            rule_generation_context=rule_generation_context,
        )
        clause_info = self._extract_clause_info(requirement_text, draft_text, ai_generation_info)
        clause_info = self._apply_rule_reference_clauses(clause_info, rule_generation_context)
        clause_info = self._apply_liandong_protection_to_unmatched_clauses(clause_info, rule_generation_context)
        clause_info["main_text"] = main_text
        clause_info["can_reference_original_clause"] = self._clause_exists_in_text(
            clause_info.get("original_clause", ""),
            main_text,
        )
        if clause_info.get("clauses"):
            clause_info["can_reference_original_clause"] = self._has_referenced_original_clause(clause_info)

        fields = self._build_fields(main_info, draft_info, ai_generation_info.get("fields", {}))
        self._apply_fields(doc, fields, clause_info)

        output = BytesIO()
        doc.save(output)
        content = output.getvalue()

        filled_fields = [name for name, value in fields.items() if value]
        missing_fields = [name for name, value in fields.items() if not value]
        if not self._build_dynamic_clause_blocks(clause_info):
            missing_fields.append("补充协议条款")

        return {
            "content": content,
            "filename": "补充协议-生成.docx",
            "filled_fields": filled_fields,
            "missing_fields": self._dedupe(missing_fields),
            "generated_clauses": self._generated_clause_names(clause_info),
            "main_contract_fields": main_context.get("fields", {}),
            "main_contract_field_details": main_context.get("field_details", {}),
            "main_contract_needs_review": bool(main_context.get("needs_review")),
            "main_contract_quality": main_context.get("quality", {}),
            "source_summary": {
                "has_requirement": bool((requirement_text or "").strip()),
                "has_main_contract": bool(main_contract_content),
                "has_draft": bool(draft_content),
                "main_contract_scanned": bool(main_context.get("is_scanned")),
                "main_contract_warnings": main_context.get("warnings", []),
                "main_contract_cache_hit": bool(main_context.get("cache_hit")),
                "rule_generation": {
                    "category": rule_generation_context.get("category"),
                    "confidence": rule_generation_context.get("confidence", 0),
                    "status": rule_generation_context.get("status", ""),
                    "message": rule_generation_context.get("message", ""),
                    "reasons": rule_generation_context.get("reasons", []),
                    "matched_rule_count": len(rule_generation_context.get("matched_rules", [])),
                    "matched_rules": [
                        {
                            "id": item.get("id"),
                            "name": item.get("name"),
                            "source_field": item.get("source_field"),
                        }
                        for item in rule_generation_context.get("matched_rules", [])
                    ],
                },
            },
        }

    def _extract_optional_text(self, content: Optional[bytes], filename: str) -> str:
        if not content:
            return ""
        return header_comparator.extract_text(content, filename or "")

    def _extract_main_contract_context(self, content: Optional[bytes], filename: str) -> Dict[str, Any]:
        if not content:
            return {"text": "", "header_info": {}, "is_scanned": False, "warnings": []}
        from app.services.document_intelligence import document_intelligence

        context = document_intelligence.extract_contract_context(content, filename or "", header_only=True)
        if not context.get("text"):
            context["text"] = header_comparator.extract_text(content, filename or "")
        return context

    def _extract_template_text(self, doc: Document) -> str:
        return "\n".join(para.text for para in doc.paragraphs if para.text.strip())

    def _build_fields(self, main_info: Dict[str, Any], draft_info: Dict[str, Any], ai_fields: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        main_parties = main_info.get("parties", {}) if main_info else {}
        draft_parties = draft_info.get("parties", {}) if draft_info else {}
        ai_fields = ai_fields if isinstance(ai_fields, dict) else {}

        contract_name = self._display_contract_name(main_info.get("contract_name")) or self._display_contract_name(draft_info.get("contract_name"))
        contract_numbers = main_info.get("contract_numbers") or draft_info.get("contract_numbers") or []
        contract_number_text = main_info.get("contract_number_text") or draft_info.get("contract_number_text") or "、".join(contract_numbers)

        return {
            "甲方": self._first(main_parties.get("party_a")) or self._first(draft_parties.get("party_a")) or ai_fields.get("甲方", ""),
            "乙方": self._first(main_parties.get("party_b")) or self._first(draft_parties.get("party_b")) or ai_fields.get("乙方", ""),
            "原合同签订日期": main_info.get("sign_date") or draft_info.get("sign_date") or ai_fields.get("原合同签订日期", ""),
            "合同编号": contract_number_text or ai_fields.get("合同编号", ""),
            "原合同名称": contract_name or ai_fields.get("原合同名称", ""),
            "房产位置": main_info.get("property_location") or draft_info.get("property_location") or ai_fields.get("房产位置", ""),
            "签约面积": main_info.get("area") or draft_info.get("area") or ai_fields.get("签约面积", ""),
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
                statement = self._build_change_statement(clause_info)
                if statement:
                    self._set_paragraph_text(para, statement)
                else:
                    self._delete_paragraph(para)

        dynamic_count = self._replace_dynamic_clause_placeholders(doc, clause_info)
        self._renumber_fixed_clauses(doc, dynamic_count)

    def _build_change_statement(self, clause_info: Dict[str, Any]) -> str:
        reason = self._clean_reason(clause_info.get("reason", ""))
        if not reason:
            matter = self._extract_application_matter(clause_info)
            if matter:
                return f"现乙方申请{matter}，双方就相关事项作出如下补充约定。"
            return "现双方就相关事项作出如下补充约定。"

        reason_prefix = f"现因{reason}，" if reason else "现"

        if clause_info.get("can_reference_original_clause"):
            subject = self._subject_confirmed_in_main_contract(clause_info)
            if subject:
                return f"{reason_prefix}申请就原合同约定的{subject}作出变更。"
            return f"{reason_prefix}申请就原合同作出变更。"

        return f"{reason_prefix}申请就原合同作出变更。"

    def _extract_application_matter(self, clause_info: Dict[str, Any]) -> str:
        for clause in clause_info.get("clauses") or []:
            if not isinstance(clause, dict):
                continue
            value = (clause.get("changed_clause") or clause.get("extra_clause") or "").strip()
            matter = self._extract_application_matter_from_text(value)
            if matter:
                return matter

        for key in ["changed_clause", "extra_clause"]:
            matter = self._extract_application_matter_from_text(clause_info.get(key, ""))
            if matter:
                return matter
        subject = (clause_info.get("subject") or "").strip()
        if subject and subject not in {"相关事项", "测试事项"}:
            return subject
        return ""

    def _extract_application_matter_from_text(self, value: str) -> str:
        text = self._clean_clause(value or "")
        if not text:
            return ""
        text = text.split("乙方实施前应取得甲方书面确认", 1)[0].strip()
        text = re.sub(r"^一、", "", text).strip()
        patterns = [
            r"(?:甲方|乙方|客户)?(?:要求|申请)(.+)",
            r"(?:甲方|乙方|客户)?需(?:要)?(.+)",
        ]
        for pattern in patterns:
            match = re.match(pattern, text)
            if match:
                matter = self._clean_clause(match.group(1))
                return matter
        return text if len(text) <= 40 else ""

    def _clean_reason(self, reason: str) -> str:
        reason = self._clean_clause(reason or "")
        generic_reasons = {"双方协商一致", "经双方协商一致", "双方一致同意", "相关事项", "业务安排调整"}
        return "" if reason in generic_reasons else reason

    def _subject_confirmed_in_main_contract(self, clause_info: Dict[str, Any]) -> str:
        subject = (clause_info.get("subject") or "").strip()
        main_text = clause_info.get("main_text", "")
        if subject and subject in main_text:
            return subject

        for clause in clause_info.get("clauses") or []:
            if not isinstance(clause, dict):
                continue
            original_clause = (clause.get("original_clause") or "").strip()
            if original_clause and self._clause_exists_in_text(original_clause, main_text):
                return subject
        return ""

    def _extract_clause_info(self, requirement_text: str, draft_text: str, ai_generation_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        draft_info = self._extract_clause_info_from_single_text(draft_text)
        ai_generation_info = ai_generation_info or {}
        if self._has_structured_clauses(ai_generation_info):
            return {
                "reason": ai_generation_info.get("reason", ""),
                "subject": ai_generation_info.get("subject", ""),
                "clause_number": ai_generation_info.get("clause_number", ""),
                "original_clause": ai_generation_info.get("original_clause", ""),
                "changed_clause": ai_generation_info.get("changed_clause", ""),
                "extra_clause": ai_generation_info.get("extra_clause", ""),
                "clauses": ai_generation_info.get("clauses", []),
            }

        requirement_info = self._extract_requirement_info(requirement_text)

        result = {}
        for key in ["reason", "subject", "clause_number", "original_clause", "changed_clause", "extra_clause"]:
            draft_value = draft_info.get(key, "")
            result[key] = draft_value if self._is_meaningful_clause_value(draft_value) else requirement_info.get(key, "")

        has_draft_clause = any(
            self._is_meaningful_clause_value(draft_info.get(key, ""))
            for key in ["original_clause", "changed_clause", "extra_clause"]
        )
        if not has_draft_clause and isinstance(requirement_info.get("clauses"), list):
            result["clauses"] = requirement_info["clauses"]

        if (
            not result.get("original_clause")
            and not result.get("changed_clause")
            and not result.get("extra_clause")
            and requirement_text.strip()
        ):
            result["extra_clause"] = requirement_text.strip()

        return result

    def _build_rule_generation_context(
        self,
        requirement_text: str,
        draft_text: str,
        main_text: str,
        filename: str = "",
    ) -> Dict[str, Any]:
        """Find generation-ready rule references from the user's materials."""
        source_text = "\n".join(
            text for text in [requirement_text or "", draft_text or ""] if text.strip()
        )
        if not source_text.strip():
            return {
                "category": None,
                "confidence": 0,
                "status": "no_generation_material",
                "message": "",
                "reasons": [],
                "matched_rules": [],
            }

        inference_text = "\n".join(
            text for text in [source_text, (main_text or "")[:4000]] if text.strip()
        )
        inferred = infer_rule_category(inference_text, filename or "")
        category = inferred.get("category")
        confidence = inferred.get("confidence", 0)
        reasons = inferred.get("reasons", [])
        if not category:
            return {
                "category": category,
                "confidence": confidence,
                "status": "low_confidence",
                "message": "未能稳定识别补充协议规则分类，本次生成未套用分类规则参考文本，生成后将继续自动审核。",
                "reasons": reasons,
                "matched_rules": [],
            }

        matched = run_rule_audit(source_text, category=category)

        generation_rules = []
        for item in matched:
            reference_text = (item.get("reference_text") or "").strip()
            suggestion = (item.get("suggestion") or "").strip()
            is_general_rule = item.get("rule_category") == "通用"
            if is_general_rule and not reference_text:
                continue
            reference = reference_text or suggestion
            if not reference:
                continue
            source_field = "reference_text" if reference_text else "suggestion"
            generation_rules.append({
                "id": item.get("id"),
                "name": item.get("name"),
                "category": category,
                "rule_category": item.get("rule_category"),
                "description": item.get("description", ""),
                "matched_content": item.get("matched_content", ""),
                "reference_text": reference,
                "source_field": source_field,
                "reference_placeholders": item.get("reference_placeholders", []),
            })

        return {
            "category": category,
            "confidence": confidence,
            "status": "matched" if confidence >= GENERATION_RULE_CONFIDENCE_THRESHOLD else "matched_low_confidence" if generation_rules else "low_confidence",
            "message": "" if generation_rules or confidence >= GENERATION_RULE_CONFIDENCE_THRESHOLD else "未能稳定识别补充协议规则分类，本次生成未套用分类规则参考文本，生成后将继续自动审核。",
            "reasons": reasons,
            "matched_rules": generation_rules,
        }

    def _apply_rule_reference_clauses(self, clause_info: Dict[str, Any], rule_context: Dict[str, Any]) -> Dict[str, Any]:
        matched_rules = rule_context.get("matched_rules") or []
        if not matched_rules:
            return clause_info

        rule_clauses = []
        for rule in matched_rules:
            reference = (rule.get("reference_text") or "").strip()
            if not reference:
                continue
            rule_clauses.append({
                "type": "supplement",
                "reference_confirmed": False,
                "clause_number": "",
                "original_clause": "",
                "changed_clause": reference,
                "extra_clause": "",
                "source": "rule_reference",
                "rule_id": rule.get("id"),
                "rule_name": rule.get("name"),
                "source_field": rule.get("source_field"),
                "reference_placeholders": rule.get("reference_placeholders", []),
            })

        if not rule_clauses:
            return clause_info

        updated = dict(clause_info or {})
        updated["clauses"] = rule_clauses
        first = rule_clauses[0]
        updated["changed_clause"] = first.get("changed_clause", "")
        updated["extra_clause"] = ""
        updated["original_clause"] = ""
        updated["clause_number"] = ""
        updated["rule_generation_applied"] = True
        updated["rule_generation_category"] = rule_context.get("category")
        return updated

    def _apply_liandong_protection_to_unmatched_clauses(
        self,
        clause_info: Dict[str, Any],
        rule_context: Dict[str, Any],
    ) -> Dict[str, Any]:
        if clause_info.get("rule_generation_applied"):
            return clause_info

        updated = dict(clause_info or {})
        clauses = updated.get("clauses")
        if isinstance(clauses, list) and clauses:
            protected_clauses = []
            for clause in clauses:
                if not isinstance(clause, dict):
                    continue
                item = dict(clause)
                key = "changed_clause" if item.get("changed_clause") else "extra_clause"
                if item.get(key):
                    item[key] = self._append_liandong_protection(item[key])
                protected_clauses.append(item)
            updated["clauses"] = protected_clauses
            first = protected_clauses[0] if protected_clauses else {}
            updated["changed_clause"] = first.get("changed_clause", "")
            updated["extra_clause"] = first.get("extra_clause", "")
            updated["liandong_protection_applied"] = True
            updated["rule_generation_status"] = rule_context.get("status")
            return updated

        for key in ["changed_clause", "extra_clause"]:
            if updated.get(key):
                updated[key] = self._append_liandong_protection(updated[key])
                updated["liandong_protection_applied"] = True
                updated["rule_generation_status"] = rule_context.get("status")
                return updated
        return updated

    def _append_liandong_protection(self, clause: str) -> str:
        clause = self._clean_clause(clause)
        if not clause:
            return clause
        protection = (
            "乙方实施前应取得甲方书面确认，并不得影响甲方及园区正常管理、通行、安全、消防、"
            "相邻权利人权益或原合同项下甲方其他权利；如因此产生任何费用、损失、处罚或第三方索赔，"
            "均由乙方自行承担并赔偿甲方因此遭受的全部损失。"
        )
        if "甲方书面确认" in clause and "乙方自行承担" in clause:
            return clause
        return f"{clause} {protection}"

    def _extract_generation_info_with_ai(
        self,
        requirement_text: str,
        draft_text: str,
        main_text: str,
        template_text: str,
        rule_generation_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not DEEPSEEK_API_KEY or not ((requirement_text or "").strip() or (draft_text or "").strip()):
            return {}

        prompt = self._build_generation_prompt(
            requirement_text=requirement_text,
            draft_text=draft_text,
            main_text=main_text,
            template_text=template_text,
            rule_generation_context=rule_generation_context,
        )
        headers = {
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {
                    "role": "system",
                    "content": "你是资深合同法务助手。请根据材料生成补充协议结构化内容，只输出合法 JSON。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }

        try:
            response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=45)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            data = json.loads(content)
            return self._normalize_ai_generation_info(data)
        except Exception as e:
            print(f"[补充协议生成] AI 综合生成失败，回退规则解析: {e}")
            return {}

    def _build_generation_prompt(
        self,
        requirement_text: str,
        draft_text: str,
        main_text: str,
        template_text: str,
        rule_generation_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        rule_context_text = self._format_rule_generation_context(rule_generation_context)
        return f"""
请根据【用户自然语言要求】、【补充协议草稿】、【主合同文本】和【补充协议模板】生成补充协议结构化内容。

重要要求:
1. 只输出 JSON，不输出 Markdown 或解释。
2. 不直接生成整份 docx，必须按 schema 输出字段和 clauses。
3. 如主合同文本中能确认被修改的原条款，clause.type 使用 "modify"，reference_confirmed 为 true，并填写 original_clause 和 changed_clause。
4. 如没有主合同、主合同中无法确认原条款、或只是新增事项，clause.type 使用 "supplement"，reference_confirmed 为 false，不要使用“原合同第...约定/现经双方一致同意变更为”话术。
5. 可以根据用户口语和草稿整理为正式协议条款，但不得编造金额、日期、主体、房号、面积、违约责任等实质信息。
6. 多个独立事项拆成多个 clauses，顺序应符合用户要求或草稿顺序。
7. fields 只填写材料中明确出现或可从主合同/草稿中稳定识别的信息。
8. 如果【命中规则参考文本】不为空，clauses 中对应条款必须逐字使用该参考文本，不得优化、改写、压缩、扩写或替换表述；参考文本中的【】待填写项也必须原样保留。
9. 如果【命中规则参考文本】为空，应站在甲方/联东方立场生成条款，加入必要的书面确认、不得影响园区管理/安全/消防/相邻权益、费用损失及第三方索赔由乙方承担等风险规避表述；不得新增用户未表达的金额、期限或解除权。

输出 JSON schema:
{{
  "fields": {{
    "甲方": "",
    "乙方": "",
    "原合同签订日期": "",
    "合同编号": "",
    "原合同名称": "",
    "房产位置": "",
    "签约面积": ""
  }},
  "reason": "变更或补充原因；没有具体原因则留空，不要写双方协商一致",
  "subject": "事项主题，没有则写相关事项",
  "clauses": [
    {{
      "type": "modify|supplement",
      "reference_confirmed": false,
      "clause_number": "原合同条款编号，没有则空字符串",
      "original_clause": "主合同中确认的原条款全文或核心内容，没有则空字符串",
      "changed_clause": "变更后的条款内容，或新增补充条款内容",
      "extra_clause": "额外补充内容，没有则空字符串"
    }}
  ]
}}

【补充协议模板】
{self._limit_text(template_text, 4000)}

【命中规则参考文本】
{rule_context_text}

【用户自然语言要求】
{self._limit_text(requirement_text, 4000)}

【补充协议草稿】
{self._limit_text(draft_text, 8000)}

【主合同文本】
{self._limit_text(main_text, 12000)}
""".strip()

    def _format_rule_generation_context(self, rule_generation_context: Optional[Dict[str, Any]]) -> str:
        matched_rules = (rule_generation_context or {}).get("matched_rules") or []
        if not matched_rules:
            return "无"

        blocks = []
        for index, rule in enumerate(matched_rules, start=1):
            reference = (rule.get("reference_text") or "").strip()
            if not reference:
                continue
            blocks.append(
                "\n".join([
                    f"{index}. 规则：{rule.get('name') or rule.get('id') or '未命名规则'}",
                    f"来源字段：{rule.get('source_field') or 'reference_text'}",
                    "参考文本（必须逐字使用，不得优化改写）：",
                    reference,
                ])
            )
        return "\n\n".join(blocks) if blocks else "无"

    def _normalize_ai_generation_info(self, data: Dict[str, Any]) -> Dict[str, Any]:
        normalized = self._normalize_ai_clause_info(data)
        raw_fields = data.get("fields") if isinstance(data, dict) else {}
        fields = {}
        if isinstance(raw_fields, dict):
            for key in ["甲方", "乙方", "原合同签订日期", "合同编号", "原合同名称", "房产位置", "签约面积"]:
                fields[key] = self._clean_clause(str(raw_fields.get(key) or ""))
        normalized["fields"] = fields
        return normalized

    def _extract_requirement_info(self, requirement_text: str) -> Dict[str, Any]:
        ai_info = self._extract_requirement_info_with_ai(requirement_text)
        if ai_info and self._has_structured_clauses(ai_info):
            return ai_info
        return self._extract_clause_info_from_single_text(requirement_text)

    def _extract_requirement_info_with_ai(self, requirement_text: str) -> Dict[str, Any]:
        requirement_text = (requirement_text or "").strip()
        if not requirement_text or not DEEPSEEK_API_KEY:
            return {}

        prompt = self._build_clause_structure_prompt(requirement_text)
        headers = {
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {
                    "role": "system",
                    "content": "你是合同补充协议条款结构化助手。只输出合法 JSON，不输出解释。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }

        try:
            response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            data = json.loads(content)
            return self._normalize_ai_clause_info(data)
        except Exception as e:
            print(f"[补充协议生成] AI 条款结构化失败，回退规则解析: {e}")
            return {}

    def _build_clause_structure_prompt(self, requirement_text: str) -> str:
        return f"""
请把用户输入的补充协议生成要求结构化为 JSON。不要编造用户没有表达的事实。

输出 JSON schema:
{{
  "reason": "变更或补充原因，没有具体原因则空字符串，不要写双方协商一致",
  "subject": "事项主题，没有则空字符串",
  "clauses": [
    {{
      "type": "modify|supplement",
      "clause_number": "原合同条款编号，没有则空字符串",
      "original_clause": "原合同原条款，没有则空字符串",
      "changed_clause": "变更后的条款内容，或新增补充条款内容",
      "extra_clause": "额外补充内容，没有则空字符串"
    }}
  ]
}}

判断规则:
1. 用户明确说“原合同第X条约定/原条款/修改前”并给出“变更为/修改为/调整为/改为”时，type 用 modify。
2. 用户只是列出新增事项、补充约定、测试项、若干条内容，type 用 supplement，不要强行补原合同条款。
3. 多个事项应拆成多个 clauses。
4. changed_clause/extra_clause 必须使用规范协议表述，但不得新增金额、日期、主体、违约责任等实质内容。
5. reason 只填写用户明确表达的原因；用户没有说原因时必须留空。

用户输入:
{requirement_text}
""".strip()

    def _normalize_ai_clause_info(self, data: Dict[str, Any]) -> Dict[str, Any]:
        clauses = data.get("clauses") if isinstance(data, dict) else []
        if not isinstance(clauses, list):
            clauses = []

        normalized_clauses = []
        for clause in clauses:
            if not isinstance(clause, dict):
                continue
            clause_type = clause.get("type") if clause.get("type") in {"modify", "supplement"} else "supplement"
            item = {
                "type": clause_type,
                "reference_confirmed": bool(clause.get("reference_confirmed")),
                "clause_number": self._clean_clause(str(clause.get("clause_number") or "")),
                "original_clause": self._clean_clause(str(clause.get("original_clause") or "")),
                "changed_clause": self._clean_clause(str(clause.get("changed_clause") or "")),
                "extra_clause": self._clean_clause(str(clause.get("extra_clause") or "")),
            }
            if item["changed_clause"] or item["extra_clause"] or item["original_clause"]:
                normalized_clauses.append(item)

        first = normalized_clauses[0] if normalized_clauses else {}
        return {
            "reason": self._clean_clause(str(data.get("reason") or "")) if isinstance(data, dict) else "",
            "subject": self._clean_clause(str(data.get("subject") or "")) if isinstance(data, dict) else "",
            "clause_number": first.get("clause_number", ""),
            "original_clause": first.get("original_clause", ""),
            "changed_clause": first.get("changed_clause", ""),
            "extra_clause": first.get("extra_clause", ""),
            "clauses": normalized_clauses,
        }

    def _has_structured_clauses(self, clause_info: Dict[str, Any]) -> bool:
        clauses = clause_info.get("clauses")
        if isinstance(clauses, list) and any(
            item.get("changed_clause") or item.get("extra_clause") or item.get("original_clause")
            for item in clauses
            if isinstance(item, dict)
        ):
            return True
        return bool(clause_info.get("changed_clause") or clause_info.get("extra_clause") or clause_info.get("original_clause"))

    def _replace_dynamic_clause_placeholders(self, doc: Document, clause_info: Dict[str, str]) -> int:
        blocks = self._build_dynamic_clause_blocks(clause_info)
        placeholders = [
            para for para in doc.paragraphs
            if (
                para.text.startswith("一、原合同第")
                or para.text.startswith("现经双方一致同意变更为")
                or para.text.startswith("二、")
            )
        ]
        if not placeholders:
            return len(blocks)

        anchor = placeholders[0]
        for index, block in enumerate(blocks, start=1):
            lines = block if isinstance(block, list) else [block]
            for line_index, line in enumerate(lines):
                prefix = f"{self._article_label(index)}、" if line_index == 0 else ""
                inserted = anchor.insert_paragraph_before(f"{prefix}{line}")
                inserted.style = anchor.style

        for para in placeholders:
            self._delete_paragraph(para)

        return len(blocks)

    def _build_dynamic_clause_blocks(self, clause_info: Dict[str, str]) -> List[List[str]]:
        structured_clauses = clause_info.get("clauses")
        if isinstance(structured_clauses, list) and structured_clauses:
            return self._build_structured_clause_blocks(structured_clauses, clause_info)

        blocks = []
        original_clause = clause_info.get("original_clause", "").strip()
        changed_clause = clause_info.get("changed_clause", "").strip()
        extra_clause = clause_info.get("extra_clause", "").strip()
        clause_number = clause_info.get("clause_number", "").strip()

        if clause_info.get("can_reference_original_clause") and original_clause and changed_clause:
            number_text = f"第{clause_number}" if clause_number else ""
            blocks.append([
                f"原合同{number_text}约定：{original_clause}",
                f"现经双方一致同意变更为：{changed_clause}",
            ])
        else:
            for value in [changed_clause, extra_clause]:
                if value and value not in [item[0] for item in blocks if item]:
                    blocks.append([value])

        return blocks

    def _build_structured_clause_blocks(self, clauses: List[Dict[str, str]], clause_info: Dict[str, Any]) -> List[List[str]]:
        blocks = []
        for clause in clauses:
            original_clause = (clause.get("original_clause") or "").strip()
            changed_clause = (clause.get("changed_clause") or "").strip()
            extra_clause = (clause.get("extra_clause") or "").strip()
            clause_number = (clause.get("clause_number") or "").strip()

            can_reference = (
                clause.get("type") == "modify"
                and original_clause
                and changed_clause
                and (
                    clause.get("reference_confirmed")
                    or self._clause_exists_in_text(original_clause, clause_info.get("main_text", ""))
                )
            )
            if can_reference:
                number_text = f"第{clause_number}" if clause_number else ""
                blocks.append([
                    f"原合同{number_text}约定：{original_clause}",
                    f"现经双方一致同意变更为：{changed_clause}",
                ])
            else:
                value = changed_clause or extra_clause
                if value:
                    blocks.append([value])
        return blocks

    def _has_referenced_original_clause(self, clause_info: Dict[str, Any]) -> bool:
        clauses = clause_info.get("clauses")
        if not isinstance(clauses, list):
            return False
        main_text = clause_info.get("main_text", "")
        return any(
            isinstance(clause, dict)
            and clause.get("type") == "modify"
            and (
                clause.get("reference_confirmed")
                or self._clause_exists_in_text(clause.get("original_clause", ""), main_text)
            )
            for clause in clauses
        )

    def _renumber_fixed_clauses(self, doc: Document, dynamic_count: int) -> None:
        fixed_clause_starts = [
            "除本补充协议约定的事项外",
            "本补充协议为原合同的组成部分",
            "本补充协议自甲乙双方签字盖章之日起生效",
        ]
        next_index = dynamic_count + 1
        for para in doc.paragraphs:
            text = para.text.strip()
            body = re.sub(r"^[一二三四五六七八九十]+、", "", text)
            if any(body.startswith(start) for start in fixed_clause_starts):
                self._set_paragraph_text(para, f"{self._article_label(next_index)}、{body}")
                next_index += 1

    def _clause_exists_in_text(self, clause: str, text: str) -> bool:
        clause_compact = re.sub(r"\s+", "", clause or "")
        text_compact = re.sub(r"\s+", "", text or "")
        if not clause_compact or not text_compact:
            return False
        return clause_compact in text_compact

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

    def _limit_text(self, value: str, max_length: int) -> str:
        value = value or ""
        if len(value) <= max_length:
            return value
        return value[:max_length] + "\n...[内容已截断]"

    def _set_paragraph_text(self, para, text: str) -> None:
        if not para.runs:
            para.add_run(text)
            return
        para.runs[0].text = text
        for run in para.runs[1:]:
            run.text = ""

    def _delete_paragraph(self, para) -> None:
        element = para._element
        element.getparent().remove(element)
        para._p = para._element = None

    def _article_label(self, index: int) -> str:
        labels = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]
        if 1 <= index <= len(labels):
            return labels[index - 1]
        return str(index)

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
        return [
            f"第{self._article_label(index)}条"
            for index, _ in enumerate(self._build_dynamic_clause_blocks(clause_info), start=1)
        ]


supplement_generator = SupplementGenerator()
