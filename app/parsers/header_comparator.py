# header_comparator.py
"""
抬头对比模块 - 对比补充协议引用的主合同基础信息与上传主合同是否一致。

规则范围：
- 上传主合同时才执行；
- 签约主体按标准角色（甲方/乙方）及别名映射比对；
- 原合同签订日期、合同名称、合同编号为基础必检项；
- 房产位置、面积仅在补充协议中出现对应引用时触发；
- 固定条款按语义点检查补充协议自身。
"""
import re
import unicodedata
import json
from io import BytesIO
from typing import Dict, List, Optional, Sequence

import requests
from docx import Document

from app.config.settings import DEEPSEEK_API_KEY, DEEPSEEK_API_URL

try:
    from PyPDF2 import PdfReader
except Exception:  # pragma: no cover - optional runtime dependency
    PdfReader = None

try:
    from PIL import Image
    import pytesseract
except Exception:  # pragma: no cover - optional OCR dependency
    Image = None
    pytesseract = None


ROLE_ALIASES = {
    "party_a": ["甲方", "出卖人", "卖方", "出售方", "转让方", "出租人", "委托方", "发包方", "服务提供方"],
    "party_b": ["乙方", "买受人", "买方", "购买方", "受让方", "承租人", "租受人", "受托方", "承包方", "服务接受方"],
}

FIELD_NAMES = {
    "party_a": "签约主体-甲方",
    "party_b": "签约主体-乙方",
    "sign_date": "原合同签订日期",
    "contract_name": "原合同名称",
    "contract_number": "合同编号",
    "property_location": "房产位置",
    "area": "签约面积",
    "fixed_clauses": "补充协议固定条款",
}


class HeaderComparator:
    """补充协议与主合同抬头/引用信息对比器。"""

    def extract_from_docx(self, file_content: bytes, filename: str = "") -> str:
        """从 DOCX 提取纯文本。"""
        try:
            doc = Document(BytesIO(file_content))
            lines = [para.text for para in doc.paragraphs if para.text.strip()]

            for table in doc.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))

            return "\n".join(lines)
        except Exception as e:
            print(f"[抬头对比] 解析DOCX失败: {filename}: {e}")
            return ""

    def extract_from_pdf(self, file_content: bytes, filename: str = "") -> str:
        """从 PDF 提取文本；文本层为空时尝试对嵌入图片 OCR。"""
        if PdfReader is None:
            print("[抬头对比] PyPDF2 不可用，跳过 PDF 文本提取")
            return ""

        try:
            reader = PdfReader(BytesIO(file_content))
        except Exception as e:
            print(f"[抬头对比] 解析PDF失败: {filename}: {e}")
            return ""

        parts: List[str] = []
        for page in reader.pages:
            try:
                text = page.extract_text() or ""
                if text.strip():
                    parts.append(text)
            except Exception:
                pass

        # 扫描 PDF 通常没有文本层，若部署环境有 tesseract，则尝试 OCR 页面内大图。
        if "".join(parts).strip() or Image is None or pytesseract is None:
            return "\n".join(parts)

        try:
            for page in reader.pages[:5]:
                for image_file in getattr(page, "images", []):
                    if len(image_file.data) < 100_000:
                        continue
                    image = Image.open(BytesIO(image_file.data))
                    text = pytesseract.image_to_string(image, lang="chi_sim+eng")
                    if text.strip():
                        parts.append(text)
        except Exception as e:
            print(f"[抬头对比] PDF OCR失败: {filename}: {e}")

        return "\n".join(parts)

    def extract_text(self, file_content: bytes, filename: str = "") -> str:
        """按文件类型提取文本。"""
        lower_name = (filename or "").lower()
        if lower_name.endswith(".pdf") or file_content[:4] == b"%PDF":
            return self.extract_from_pdf(file_content, filename)
        return self.extract_from_docx(file_content, filename)

    def compare(self, supplement_content: bytes, supplement_filename: str,
                main_content: Optional[bytes] = None, main_filename: Optional[str] = None) -> Dict:
        """对比补充协议与主合同的抬头/引用字段。"""
        print(f"[抬头对比] 开始对比: {supplement_filename}")

        if not main_content:
            return {
                "skipped": True,
                "message": "未上传主合同",
                "items": [],
                "summary": {"total": 0, "matched": 0, "mismatched": 0}
            }

        supplement_text = self.extract_text(supplement_content, supplement_filename)
        from app.services.document_intelligence import document_intelligence

        main_context = document_intelligence.extract_contract_context(
            main_content,
            main_filename or "",
            header_only=True,
        )
        main_text = main_context.get("text") or self.extract_text(main_content, main_filename or "")

        supplement = self.extract_supplement_info(supplement_text)
        main = self.extract_main_info(
            main_text,
            apply_ai_fallback=not bool(main_context.get("is_scanned") and main_context.get("header_info")),
        )
        main = self._merge_enhanced_header_info(
            main,
            main_context.get("header_info") or {},
            prefer_enhanced=bool(main_context.get("is_scanned")),
        )

        print(f"[抬头对比] 补充协议字段: {self._available_keys(supplement)}")
        print(f"[抬头对比] 主合同字段: {self._available_keys(main)}")

        items: List[Dict] = []
        items.extend(self._compare_parties(supplement, main))
        items.append(self._compare_simple("sign_date", supplement.get("sign_date"), main.get("sign_date"), "日期不一致"))
        items.append(self._compare_contract_name(supplement.get("contract_name"), main.get("contract_name")))
        items.append(self._compare_contract_numbers(supplement, main))

        if supplement.get("references_property_location"):
            items.append(self._compare_location(supplement.get("property_location"), main.get("property_location")))

        if supplement.get("references_area"):
            items.append(self._compare_area(supplement.get("area"), main.get("area")))

        items.append(self._check_fixed_clauses(supplement_text))

        matched_count = sum(1 for item in items if item["matched"])
        total_count = len(items)

        result = {
            "skipped": False,
            "supplement_filename": supplement_filename,
            "main_filename": main_filename or "unknown",
            "items": items,
            "summary": {
                "total": total_count,
                "matched": matched_count,
                "mismatched": total_count - matched_count
            }
        }

        print(f"[抬头对比] 完成: 匹配{matched_count}/{total_count}")
        return result

    def _merge_enhanced_header_info(self, info: Dict, enhanced: Dict, prefer_enhanced: bool = False) -> Dict:
        if not enhanced:
            return info

        merged = dict(info or {})
        parties = dict(merged.get("parties") or {"party_a": [], "party_b": []})
        enhanced_parties = enhanced.get("parties") or {}
        for role in ["party_a", "party_b"]:
            values = enhanced_parties.get(role) or []
            if isinstance(values, str):
                values = [values]
            if values and (prefer_enhanced or not parties.get(role)):
                parties[role] = self._dedupe([self._clean_party_name(value) for value in values if value])
        merged["parties"] = parties

        for key in ["sign_date", "contract_name", "contract_number_text", "contract_numbers", "property_location", "area"]:
            value = enhanced.get(key)
            if value and (prefer_enhanced or not merged.get(key) or (key == "property_location" and self._is_weak_location(merged.get(key)))):
                merged[key] = value
        return merged

    def extract_supplement_info(self, text: str) -> Dict:
        """抽取补充协议引用的原合同信息。"""
        info = {
            "parties": self._extract_parties(text),
            "references_property_location": self._detect_location_reference(text),
            "references_area": self._detect_area_reference(text),
        }

        reference = self._extract_original_contract_reference(text)
        info.update(reference)

        if info["references_property_location"]:
            info["property_location"] = self._extract_property_location(text)
        if info["references_area"]:
            info["area"] = self._extract_area(text)

        return self._apply_ai_extraction_fallback(text, info, is_supplement=True)

    def extract_main_info(self, text: str, apply_ai_fallback: bool = True) -> Dict:
        """抽取主合同基础信息。"""
        info = {
            "parties": self._extract_parties(text),
            "sign_date": self._extract_main_sign_date(text),
            "contract_name": self._extract_main_contract_name(text),
            "property_location": self._extract_property_location(text),
            "area": self._extract_area(text),
        }
        info.update(self._extract_main_contract_number_info(text))
        if not apply_ai_fallback:
            return info
        return self._apply_ai_extraction_fallback(text, info, is_supplement=False)

    def _extract_original_contract_reference(self, text: str) -> Dict:
        normalized = self._compact_lines(text)
        result: Dict = {}

        patterns = [
            # 于2026年02月28日签订了《xxx》（合同编号：yyy）
            r"于\s*(?P<date>\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)\s*签[订定](?:了|的)?\s*《(?P<name>[^》]+)》\s*[（(]\s*合同编号\s*[：:]\s*(?P<number>.+?号)\s*[）)]",
            # 于2026年5月25日签订的编号为yyy的xxx（以下简称“原合同”）
            r"于\s*(?P<date>\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)\s*签[订定](?:了|的)?\s*编号为\s*(?P<number>.+?)\s*的\s*(?P<name>[^，。,；;（）()]+?合同)",
            # 于2025-02-28签定编号为yyy的【xxx】合同（下称“原合同”）
            r"于\s*(?P<date>\d{4}[-/.]\d{1,2}[-/.]\d{1,2})\s*签[订定](?:了|的)?\s*编号为\s*(?P<number>.+?)\s*的\s*(?P<name>[^，。,；;（）()]+?合同)",
            # 于2026年5月25日签订的xxx（合同编号：yyy）
            r"于\s*(?P<date>\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)\s*签[订定](?:了|的)?\s*(?P<name>[^，。,；;（）()]+?合同)\s*[（(]\s*(?:合同编号|编号)\s*[：:]\s*(?P<number>.+?号)\s*[）)]",
        ]

        for pattern in patterns:
            match = re.search(pattern, normalized)
            if not match:
                continue
            result["sign_date"] = self._normalize_date(match.group("date"))
            result["contract_name"] = self._normalize_contract_name(match.group("name"))
            result["contract_number_text"] = self._clean_contract_number_text(match.group("number"))
            result["contract_numbers"] = self._expand_contract_numbers(match.group("number"))
            return result

        # 兜底：分散抽取日期、合同名称、编号。
        date = self._extract_date_after_signed(normalized)
        if date:
            result["sign_date"] = date

        name_match = re.search(r"《([^》]+?合同)》", normalized)
        if name_match:
            result["contract_name"] = self._normalize_contract_name(name_match.group(1))

        number_match = re.search(r"(?:合同编号|原合同编号|主合同编号)\s*[：:]\s*([^，。,；;）)\n]+)", normalized)
        if number_match:
            result["contract_number_text"] = self._clean_contract_number_text(number_match.group(1))
            result["contract_numbers"] = self._expand_contract_numbers(number_match.group(1))

        return result

    def _extract_parties(self, text: str) -> Dict[str, List[str]]:
        parties = {"party_a": [], "party_b": []}
        alias_to_role = {alias: role for role, aliases in ROLE_ALIASES.items() for alias in aliases}

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or len(line) > 120:
                continue

            match = re.match(r"^(?P<label>甲方|乙方)(?:[（(](?P<alias>[^）)]+)[）)])?\s*[：:]\s*(?P<name>.+)$", line)
            if match:
                role = "party_a" if match.group("label") == "甲方" else "party_b"
                name = self._clean_party_name(match.group("name"))
                if name:
                    parties[role].append(name)
                continue

            match = re.match(
                r"^(?P<label>出卖人|卖方|出售方|转让方|出租人|委托方|发包方|服务提供方|买受人|买方|购买方|受让方|承租人|租受人|受托方|承包方|服务接受方)"
                r"(?:[（(]以下简称(?P<role>甲方|乙方)[）)])?\s*[：:]\s*(?P<name>.+)$",
                line
            )
            if match:
                role = "party_a" if match.group("role") == "甲方" else "party_b" if match.group("role") == "乙方" else alias_to_role.get(match.group("label"))
                name = self._clean_party_name(match.group("name"))
                if role and name:
                    parties[role].append(name)

        return {role: self._dedupe(values) for role, values in parties.items()}

    def _clean_party_name(self, value: str) -> str:
        value = re.split(r"\s{2,}|授权|签订日期|法定代表人|地址|统一社会信用代码", value.strip())[0]
        value = re.sub(r"[：:]\s*$", "", value).strip()
        if not value or value in {"甲方", "乙方", "/", "（盖章）", "(盖章)"}:
            return ""
        if any(token in value for token in ["盖章", "签字", "签章"]):
            return ""
        return value

    def _extract_main_sign_date(self, text: str) -> Optional[str]:
        match = re.search(r"签[订定]日期\s*[：:]?\s*(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)", text)
        if match:
            return self._normalize_date(match.group(1))
        return self._extract_date_after_signed(text)

    def _extract_date_after_signed(self, text: str) -> Optional[str]:
        match = re.search(r"于\s*(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)\s*签[订定]", text)
        if match:
            return self._normalize_date(match.group(1))
        return None

    def _extract_main_contract_name(self, text: str) -> Optional[Dict]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        for line in lines[:30]:
            match = re.search(r"(【[^】]+】[^。\n]{0,40}?合同)", line)
            if match:
                return self._normalize_contract_name(match.group(1))

        for line in lines[:30]:
            if "合同" in line and "合同编号" not in line and "签订" not in line and len(line) <= 80:
                return self._normalize_contract_name(line)

        return None

    def _extract_main_contract_number_info(self, text: str) -> Dict:
        for line in text.splitlines()[:30]:
            if "合同编号" not in line:
                continue
            raw = re.split(r"合同编号\s*[：:]", line, maxsplit=1)
            if len(raw) != 2:
                continue
            value = raw[1].strip()
            if value and value not in {"号", "：", ":"} and re.search(r"[A-Za-z0-9\u4e00-\u9fff]", value.replace("号", "")):
                return {
                    "contract_number_text": self._clean_contract_number_text(value),
                    "contract_numbers": self._expand_contract_numbers(value),
                }

        compact = self._compact_lines(text)
        patterns = [
            r"合同编号\s*[：:]\s*(.+?号)",
            r"合同编号\s*[：:]\s*([A-Za-z0-9\u4e00-\u9fff（）()【】\-\s、,，]+?)(?=签[订定]日期|甲方|乙方|出卖人|买受人|项目名称|$)",
        ]
        for pattern in patterns:
            match = re.search(pattern, compact)
            if match:
                value = match.group(1).strip()
                if value and not value.startswith("号"):
                    return {
                        "contract_number_text": self._clean_contract_number_text(value),
                        "contract_numbers": self._expand_contract_numbers(value),
                    }
        return {"contract_number_text": "", "contract_numbers": []}

    def _detect_location_reference(self, text: str) -> bool:
        return bool(re.search(
            r"(房产位置|厂房位置|房屋位置)\s*(?:为|：|:)|"
            r"坐落于|房号\s*(?:为|：|:)|"
            r"(?:厂房编号|房产编号|物业编号|房屋编号)\s*(?:为|：|:)",
            text
        ))

    def _detect_area_reference(self, text: str) -> bool:
        return bool(re.search(r"(签约面积|预测建筑面积|房产面积|房屋面积|面积为|面积共)", text))

    def _extract_property_location(self, text: str) -> Optional[str]:
        candidates: List[str] = []
        patterns = [
            r"(?:房产位置|厂房位置|房屋位置)\s*(?:为|：|:)\s*([^，。,；;\n]+)",
            r"坐落于\s*([^。\n]+)",
            r"第\s*[\w一二三四五六七八九十]+\s*(?:期|区)?[^。\n]{0,30}?号楼[^。\n]{0,30}?层[^。\n]{0,30}?(?:编号为\s*[\w#-]+)?",
            r"(?:厂房编号|房产编号|物业编号|房屋编号)\s*(?:为|：|:)\s*([\w#-]+)",
        ]
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                value = match.group(1) if match.groups() else match.group(0)
                value = value.strip()
                if value and not self._is_duplicate_location_candidate(value, candidates):
                    candidates.append(value)

        if candidates:
            return " ".join(candidates[:3])
        return None

    def _is_duplicate_location_candidate(self, value: str, candidates: Sequence[str]) -> bool:
        normalized = self._normalize_location(value)
        if not normalized:
            return True
        for candidate in candidates:
            existing = self._normalize_location(candidate)
            if normalized == existing or normalized in existing:
                return True
        return False

    def _extract_area(self, text: str) -> Optional[str]:
        patterns = [
            r"(?:签约面积|预测建筑面积|建筑面积|房屋面积)(?:共|为|：|:)?\s*(\d+(?:\.\d+)?)\s*(?:平方米|㎡|m²)",
            r"面积(?:共|为|：|:)?\s*(\d+(?:\.\d+)?)\s*(?:平方米|㎡|m²)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return self._normalize_area(match.group(1))
        return None

    def _check_fixed_clauses(self, supplement_text: str) -> Dict:
        checks = {
            "原合同继续适用": [
                "除本补充协议约定的事项外",
                "未约定的",
                "按原合同执行",
                "按照原合同约定执行",
            ],
            "组成部分": [
                "本补充协议为原合同的组成部分",
                "作为原合同组成部分",
            ],
            "冲突适用补充协议": [
                "有冲突之处，适用本补充协议",
                "不一致的，以本补充协议为准",
                "冲突之处适用本补充协议",
            ],
            "生效份数效力": [
                "生效",
                "一式",
                "同等法律效力",
            ],
        }

        missing = []
        compact = re.sub(r"\s+", "", supplement_text)
        for name, signals in checks.items():
            if not any(re.sub(r"\s+", "", signal) in compact for signal in signals):
                missing.append(name)

        matched = not missing
        return {
            "field_key": "fixed_clauses",
            "field_name": FIELD_NAMES["fixed_clauses"],
            "supplement_value": "完整" if matched else f"缺少：{'、'.join(missing)}",
            "main_value": "不适用",
            "matched": matched,
            "suggestion": None if matched else "请补充或核实补充协议固定条款"
        }

    def _compare_parties(self, supplement: Dict, main: Dict) -> List[Dict]:
        items = []
        supp_parties = supplement.get("parties", {})
        main_parties = main.get("parties", {})

        for role in ["party_a", "party_b"]:
            supp_values = supp_parties.get(role, [])
            main_values = main_parties.get(role, [])
            supp_value = supp_values[0] if supp_values else ""
            main_value = main_values[0] if main_values else ""
            matched = bool(supp_value and main_value and self._normalize_party(supp_value) == self._normalize_party(main_value))
            suggestion = None
            if not matched:
                if main_value:
                    suggestion = f"主合同对应主体为“{main_value}”，请确认补充协议主体是否正确"
                else:
                    suggestion = "主合同中未识别到对应主体，请人工核实"

            items.append({
                "field_key": role,
                "field_name": FIELD_NAMES[role],
                "supplement_value": supp_value,
                "main_value": main_value,
                "matched": matched,
                "suggestion": suggestion
            })

        return items

    def _compare_simple(self, field_key: str, supplement_value: Optional[str], main_value: Optional[str], mismatch_hint: str) -> Dict:
        matched = bool(supplement_value and main_value and supplement_value == main_value)
        suggestion = None if matched else (f"主合同中该字段为“{main_value}”，请确认补充协议是否填写正确" if main_value else mismatch_hint)
        return {
            "field_key": field_key,
            "field_name": FIELD_NAMES[field_key],
            "supplement_value": supplement_value or "",
            "main_value": main_value or "",
            "matched": matched,
            "suggestion": suggestion
        }

    def _compare_contract_name(self, supplement_name: Optional[Dict], main_name: Optional[Dict]) -> Dict:
        matched = False
        if supplement_name and main_name:
            matched = self._contract_name_matches(supplement_name, main_name)

        return {
            "field_key": "contract_name",
            "field_name": FIELD_NAMES["contract_name"],
            "supplement_value": self._display_contract_name(supplement_name),
            "main_value": self._display_contract_name(main_name),
            "matched": matched,
            "suggestion": None if matched else "请核实补充协议引用的原合同名称是否与主合同标题一致"
        }

    def _compare_contract_numbers(self, supplement: Dict, main: Dict) -> Dict:
        supplement_numbers = supplement.get("contract_numbers", [])
        main_numbers = main.get("contract_numbers", [])
        supp_set = {self._normalize_contract_number(n) for n in supplement_numbers if n}
        main_set = {self._normalize_contract_number(n) for n in main_numbers if n}

        matched = bool(supp_set and main_set and supp_set == main_set)
        if not matched and supp_set and main_set:
            matched = bool(supp_set & main_set) and supp_set.issubset(main_set)

        suggestion = None
        if not matched:
            if not main_set:
                suggestion = "主合同中未识别到合同编号，请人工核实"
            elif supp_set.isdisjoint(main_set):
                suggestion = "补充协议引用的合同编号与主合同编号无交集"
            else:
                suggestion = "补充协议引用的合同编号与主合同编号仅部分匹配"

        return {
            "field_key": "contract_number",
            "field_name": FIELD_NAMES["contract_number"],
            "supplement_value": supplement.get("contract_number_text") or "、".join(supplement_numbers),
            "main_value": main.get("contract_number_text") or "、".join(main_numbers),
            "matched": matched,
            "suggestion": suggestion
        }

    def _compare_location(self, supplement_location: Optional[str], main_location: Optional[str]) -> Dict:
        matched = bool(
            supplement_location and main_location and
            self._normalize_location(supplement_location) == self._normalize_location(main_location)
        )
        return {
            "field_key": "property_location",
            "field_name": FIELD_NAMES["property_location"],
            "supplement_value": supplement_location or "",
            "main_value": main_location or "",
            "matched": matched,
            "suggestion": None if matched else "补充协议引用的房产位置与主合同不一致或识别不完整"
        }

    def _compare_area(self, supplement_area: Optional[str], main_area: Optional[str]) -> Dict:
        matched = bool(supplement_area and main_area and self._normalize_area(supplement_area) == self._normalize_area(main_area))
        return {
            "field_key": "area",
            "field_name": FIELD_NAMES["area"],
            "supplement_value": supplement_area or "",
            "main_value": main_area or "",
            "matched": matched,
            "suggestion": None if matched else "补充协议签约面积与主合同预测建筑面积不一致"
        }

    def _contract_name_matches(self, supplement_name: Dict, main_name: Dict) -> bool:
        supp_full = supplement_name.get("full", "")
        main_full = main_name.get("full", "")
        if supp_full == main_full:
            return True
        if self._append_contract_suffix(supp_full) == main_full:
            return True
        if supplement_name.get("project") and main_name.get("project"):
            return (
                supplement_name.get("project") == main_name.get("project") and
                supplement_name.get("type") == main_name.get("type")
            )
        return False

    def _normalize_contract_name(self, name: str) -> Dict:
        name = self._normalize_general(name)
        name = re.sub(r"^[《]+|[》]+$", "", name)

        result = {"full": name}
        match = re.match(r"^【(?P<project>[^】]+)】(?P<type>.+)$", name)
        if match:
            result["project"] = self._normalize_general(match.group("project"))
            result["type"] = self._normalize_general(match.group("type"))
        return result

    def _display_contract_name(self, value: Optional[Dict]) -> str:
        return value.get("full", "") if value else ""

    def _append_contract_suffix(self, name: str) -> str:
        return name if name.endswith("合同") else f"{name}合同"

    def _expand_contract_numbers(self, raw: str) -> List[str]:
        raw = self._normalize_general(raw)
        raw = raw.strip(" ：:，,。；;")
        raw = re.sub(r"^(合同编号|主合同编号|原合同编号)\s*[：:]", "", raw)
        raw = raw.replace("，", "、").replace(",", "、").replace("；", "、").replace(";", "、")
        raw = re.sub(r"\s+", "", raw)

        suffix_has_hao = raw.endswith("号")
        raw_without_hao = raw[:-1] if suffix_has_hao else raw
        parts = [part[:-1] if part.endswith("号") else part for part in raw_without_hao.split("、") if part]
        if not parts:
            return []

        first_match = re.match(r"^(.*?)(\d+)$", parts[0])
        if not first_match or len(parts) == 1:
            return [raw if suffix_has_hao else f"{raw}号"]

        prefix = first_match.group(1)
        expanded = []
        for part in parts:
            if re.fullmatch(r"\d+", part):
                expanded.append(f"{prefix}{part}号")
            else:
                expanded.append(f"{part}号" if not part.endswith("号") else part)
        return expanded

    def _apply_ai_extraction_fallback(self, text: str, info: Dict, is_supplement: bool) -> Dict:
        if not DEEPSEEK_API_KEY or not text.strip():
            return info

        if not self._needs_ai_extraction(info, is_supplement):
            return info

        ai_info = self._extract_header_info_with_ai(text, is_supplement)
        if not ai_info:
            return info

        parties = info.get("parties") or {"party_a": [], "party_b": []}
        ai_parties = ai_info.get("parties") or {}
        if not parties.get("party_a") and ai_parties.get("party_a"):
            parties["party_a"] = [ai_parties["party_a"]]
        if not parties.get("party_b") and ai_parties.get("party_b"):
            parties["party_b"] = [ai_parties["party_b"]]
        info["parties"] = parties

        if not info.get("sign_date") and ai_info.get("sign_date"):
            info["sign_date"] = self._normalize_date(ai_info["sign_date"])
        if not info.get("contract_name") and ai_info.get("contract_name"):
            info["contract_name"] = self._normalize_contract_name(ai_info["contract_name"])
        if not info.get("contract_numbers") and ai_info.get("contract_numbers"):
            info["contract_numbers"] = self._expand_ai_contract_numbers(ai_info["contract_numbers"])
            info["contract_number_text"] = ai_info.get("contract_number_text") or "、".join(ai_info["contract_numbers"])
        if self._is_weak_location(info.get("property_location")) and ai_info.get("property_location"):
            info["property_location"] = ai_info["property_location"]
        if not info.get("area") and ai_info.get("area"):
            info["area"] = self._normalize_area(ai_info["area"])

        return info

    def _needs_ai_extraction(self, info: Dict, is_supplement: bool) -> bool:
        parties = info.get("parties") or {}
        missing_base = (
            not parties.get("party_a")
            or not parties.get("party_b")
            or not info.get("sign_date")
            or not info.get("contract_name")
            or not info.get("contract_numbers")
        )
        weak_location = self._is_weak_location(info.get("property_location"))
        missing_area = is_supplement and info.get("references_area") and not info.get("area")
        return bool(missing_base or weak_location or missing_area)

    def _extract_header_info_with_ai(self, text: str, is_supplement: bool) -> Dict:
        prompt = f"""
请从以下{'补充协议' if is_supplement else '主合同'}文本中抽取抬头/原合同引用字段，只输出 JSON，不要输出解释。

输出 JSON schema:
{{
  "parties": {{"party_a": "", "party_b": ""}},
  "sign_date": "YYYY-MM-DD 或空字符串",
  "contract_name": "原合同/主合同名称，含【项目】标题则保留完整名称",
  "contract_number_text": "合同编号原文",
  "contract_numbers": ["合同编号1", "合同编号2"],
  "property_location": "房产/厂房位置，尽量不要重复片段",
  "area": "面积，如 13220㎡"
}}

抽取要求:
1. 不要编造文本中没有的信息。
2. contract_number_text 保留文本中的原始编号写法；contract_numbers 可用于比对，遇到 ABC-001、002号 可展开为 ABC-001号、ABC-002号。
3. 补充协议中若引用原合同，请抽取被引用原合同的信息。
4. 房产位置只保留位置和楼栋房号，不要把合同编号当作房产编号。

文本:
{self._limit_text(text, 12000)}
""".strip()
        headers = {
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "你是合同字段结构化抽取助手。只输出合法 JSON。"},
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
            return self._normalize_ai_header_info(data)
        except Exception as e:
            print(f"[抬头对比] AI 抽取兜底失败: {e}")
            return {}

    def _normalize_ai_header_info(self, data: Dict) -> Dict:
        if not isinstance(data, dict):
            return {}
        parties = data.get("parties") if isinstance(data.get("parties"), dict) else {}
        return {
            "parties": {
                "party_a": self._clean_party_name(str(parties.get("party_a") or "")),
                "party_b": self._clean_party_name(str(parties.get("party_b") or "")),
            },
            "sign_date": self._normalize_general(data.get("sign_date") or ""),
            "contract_name": self._normalize_general(data.get("contract_name") or ""),
            "contract_number_text": self._clean_contract_number_text(str(data.get("contract_number_text") or "")),
            "contract_numbers": data.get("contract_numbers") if isinstance(data.get("contract_numbers"), list) else [],
            "property_location": self._normalize_general(data.get("property_location") or ""),
            "area": self._normalize_general(data.get("area") or ""),
        }

    def _expand_ai_contract_numbers(self, values: Sequence[str]) -> List[str]:
        result: List[str] = []
        for value in values:
            result.extend(self._expand_contract_numbers(str(value)))
        return self._dedupe_general(result)

    def _dedupe_general(self, values: Sequence[str]) -> List[str]:
        result = []
        seen = set()
        for value in values:
            key = self._normalize_general(value)
            if key and key not in seen:
                seen.add(key)
                result.append(value)
        return result

    def _is_weak_location(self, value: Optional[str]) -> bool:
        if not value:
            return True
        compact = self._normalize_location(value)
        if len(compact) < 4:
            return True
        tokens = re.findall(r"第\d+号楼\d+层", compact)
        return len(tokens) != len(set(tokens))

    def _normalize_contract_number(self, value: str) -> str:
        value = self._normalize_general(value)
        value = re.sub(r"\s+", "", value)
        value = value[:-1] if value.endswith("号") else value
        return value

    def _clean_contract_number_text(self, value: str) -> str:
        value = self._normalize_general(value)
        value = re.sub(r"^(合同编号|主合同编号|原合同编号)\s*[：:]", "", value)
        return value.strip(" ：:，,。；;")

    def _normalize_party(self, value: str) -> str:
        return re.sub(r"[\s,。，、（）()]", "", self._normalize_general(value))

    def _normalize_area(self, value: str) -> str:
        match = re.search(r"\d+(?:\.\d+)?", str(value))
        if not match:
            return ""
        number = float(match.group(0))
        return f"{number:g}㎡"

    def _normalize_date(self, value: str) -> str:
        match = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", value)
        if not match:
            match = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", value)
        if not match:
            return self._normalize_general(value)
        year, month, day = match.groups()
        return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"

    def _normalize_location(self, value: str) -> str:
        return re.sub(r"[\s,。，、；;（）()]", "", self._normalize_general(value))

    def _normalize_general(self, value: str) -> str:
        value = unicodedata.normalize("NFKC", str(value or ""))
        return re.sub(r"\s+", " ", value).strip()

    def _limit_text(self, value: str, max_length: int) -> str:
        value = value or ""
        if len(value) <= max_length:
            return value
        return value[:max_length] + "\n...[内容已截断]"

    def _compact_lines(self, text: str) -> str:
        return re.sub(r"\s+", "", self._normalize_general(text))

    def _dedupe(self, values: Sequence[str]) -> List[str]:
        result = []
        seen = set()
        for value in values:
            key = self._normalize_party(value)
            if key and key not in seen:
                seen.add(key)
                result.append(value)
        return result

    def _available_keys(self, info: Dict) -> List[str]:
        keys = []
        if info.get("parties", {}).get("party_a"):
            keys.append("party_a")
        if info.get("parties", {}).get("party_b"):
            keys.append("party_b")
        for key in ["sign_date", "contract_name", "contract_numbers", "property_location", "area"]:
            if info.get(key):
                keys.append(key)
        return keys


header_comparator = HeaderComparator()


def compare_headers(supplement_content: bytes, supplement_filename: str,
                    main_content: Optional[bytes] = None, main_filename: Optional[str] = None) -> Dict:
    """对比补充协议与主合同的抬头字段（便捷函数）。"""
    return header_comparator.compare(
        supplement_content, supplement_filename,
        main_content, main_filename
    )
