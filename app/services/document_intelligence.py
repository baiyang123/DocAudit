import json
import os
import re
import unicodedata
import copy
import hashlib
from io import BytesIO
from typing import Any, Dict, List, Optional, Sequence

import requests
from docx import Document
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from app.config import settings

try:
    import fitz  # PyMuPDF
except Exception:  # pragma: no cover - optional runtime dependency
    fitz = None

try:
    import pytesseract
except Exception:  # pragma: no cover - optional runtime dependency
    pytesseract = None


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif"}
SCANNED_TEXT_THRESHOLD = 80


class DocumentIntelligenceService:
    """增强扫描件/图片的文本和主合同抬头字段抽取。"""

    def __init__(self):
        self._context_cache: Dict[str, Dict[str, Any]] = {}

    def extract_contract_context(
        self,
        file_content: bytes,
        filename: str = "",
        *,
        header_only: bool = False,
        max_pages: int = 3,
        fallback_max_pages: int = 5,
        use_ai: bool = True,
    ) -> Dict[str, Any]:
        cache_key = self._build_cache_key(file_content, filename, header_only, max_pages, fallback_max_pages, use_ai)
        if cache_key in self._context_cache:
            cached = copy.deepcopy(self._context_cache[cache_key])
            cached["cache_hit"] = True
            return cached

        ext = os.path.splitext(filename or "")[1].lower()
        pages: List[Dict[str, Any]] = []
        warnings: List[str] = []
        is_scanned = False
        text = ""

        try:
            if ext == ".docx":
                text = self._extract_docx_text(file_content)
                pages.append({"page": 1, "text": text, "source": "docx_text"})
            elif ext in IMAGE_EXTENSIONS:
                is_scanned = True
                text = self._ocr_image_bytes(file_content, warnings)
                pages.append({"page": 1, "text": text, "source": "ocr"})
            elif ext == ".pdf" or file_content[:4] == b"%PDF":
                pdf_text, pdf_pages = self._extract_pdf_text(file_content, max_pages if header_only else None)
                if len(self._compact(pdf_text)) >= SCANNED_TEXT_THRESHOLD:
                    text = pdf_text
                    pages.extend(pdf_pages)
                else:
                    is_scanned = True
                    ocr_pages = self._ocr_pdf_pages(file_content, max_pages, warnings, header_mode=header_only)
                    pages.extend(ocr_pages)
                    text = "\n\n".join(page.get("text", "") for page in ocr_pages if page.get("text"))
            else:
                warnings.append(f"不支持的增强解析格式: {ext or 'unknown'}")
        except Exception as e:
            warnings.append(f"增强解析失败: {e}")

        header_info: Dict[str, Any] = {}
        if use_ai and text.strip() and is_scanned:
            header_info = self._extract_header_info_with_ai(text, warnings, filename=filename)
            if (
                header_only
                and self._needs_more_header_pages(header_info)
                and fallback_max_pages > max_pages
                and (ext == ".pdf" or file_content[:4] == b"%PDF")
            ):
                fallback_pages = self._ocr_pdf_pages(file_content, fallback_max_pages, warnings, header_mode=True)
                fallback_text = "\n\n".join(page.get("text", "") for page in fallback_pages if page.get("text"))
                fallback_header_info = self._extract_header_info_with_ai(fallback_text, warnings, filename=filename) if fallback_text.strip() else {}
                if self._header_score(fallback_header_info) > self._header_score(header_info):
                    pages = fallback_pages
                    text = fallback_text
                    header_info = fallback_header_info

        field_details = self._build_field_details(header_info, is_scanned=is_scanned)
        quality = self._build_quality_summary(
            text=text,
            pages=pages,
            is_scanned=is_scanned,
            header_info=header_info,
            warnings=warnings,
            field_details=field_details,
        )
        result = {
            "text": text,
            "pages": pages,
            "is_scanned": is_scanned,
            "header_info": header_info,
            "fields": header_info,
            "field_details": field_details,
            "warnings": warnings,
            "quality": quality,
            "needs_review": any(detail.get("needs_review") for detail in field_details.values()),
            "source": "ocr_deepseek" if header_info else ("ocr" if is_scanned else "text"),
            "cache_hit": False,
        }
        self._context_cache[cache_key] = copy.deepcopy(result)
        return result

    def clear_cache(self) -> None:
        self._context_cache.clear()

    def _build_cache_key(
        self,
        file_content: bytes,
        filename: str,
        header_only: bool,
        max_pages: int,
        fallback_max_pages: int,
        use_ai: bool,
    ) -> str:
        digest = hashlib.sha256(file_content).hexdigest()
        return "|".join([
            digest,
            filename or "",
            str(header_only),
            str(max_pages),
            str(fallback_max_pages),
            str(use_ai),
        ])

    def _needs_more_header_pages(self, header_info: Dict[str, Any]) -> bool:
        return self._header_score(header_info) < 4

    def _header_score(self, header_info: Dict[str, Any]) -> int:
        if not header_info:
            return 0
        parties = header_info.get("parties") or {}
        score = 0
        if parties.get("party_a"):
            score += 1
        if parties.get("party_b"):
            score += 1
        for key in ["sign_date", "contract_name", "contract_numbers"]:
            if header_info.get(key):
                score += 1
        return score

    def _build_field_details(self, header_info: Dict[str, Any], *, is_scanned: bool) -> Dict[str, Dict[str, Any]]:
        if not header_info:
            return {}

        evidence = header_info.get("evidence", "")
        source = header_info.get("source") or ("deepseek_ocr_structured" if is_scanned else "text")
        corrected_fields = set(header_info.get("_corrected_fields") or [])
        details: Dict[str, Dict[str, Any]] = {}

        field_values = {
            "party_a": self._first((header_info.get("parties") or {}).get("party_a")),
            "party_b": self._first((header_info.get("parties") or {}).get("party_b")),
            "sign_date": header_info.get("sign_date", ""),
            "contract_name": (header_info.get("contract_name") or {}).get("full", "") if isinstance(header_info.get("contract_name"), dict) else header_info.get("contract_name", ""),
            "contract_number": header_info.get("contract_number_text") or self._first(header_info.get("contract_numbers")),
            "property_location": header_info.get("property_location", ""),
            "area": header_info.get("area", ""),
        }

        for key, value in field_values.items():
            if not value:
                continue
            corrected = key in corrected_fields
            details[key] = {
                "value": value,
                "source": source,
                "evidence": evidence,
                "confidence": "中" if corrected or is_scanned else "高",
                "needs_review": bool(is_scanned and key in {"party_a", "party_b", "contract_number", "contract_name", "sign_date", "property_location", "area"}),
                "corrected": corrected,
            }
        return details

    def _build_quality_summary(
        self,
        *,
        text: str,
        pages: List[Dict[str, Any]],
        is_scanned: bool,
        header_info: Dict[str, Any],
        warnings: List[str],
        field_details: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        required = ["party_a", "party_b", "sign_date", "contract_name", "contract_number"]
        missing = [key for key in required if key not in field_details]
        return {
            "text_length": len(text or ""),
            "page_count": len(pages),
            "is_scanned": is_scanned,
            "header_score": self._header_score(header_info),
            "missing_required_fields": missing,
            "warning_count": len(warnings),
            "needs_review": any(detail.get("needs_review") for detail in field_details.values()),
        }

    def _extract_docx_text(self, file_content: bytes) -> str:
        doc = Document(BytesIO(file_content))
        lines = [para.text for para in doc.paragraphs if para.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    lines.append(" | ".join(cells))
        return "\n".join(lines)

    def _extract_pdf_text(self, file_content: bytes, max_pages: Optional[int]) -> tuple[str, List[Dict[str, Any]]]:
        if fitz is None:
            return "", []

        doc = fitz.open(stream=file_content, filetype="pdf")
        pages: List[Dict[str, Any]] = []
        page_limit = min(len(doc), max_pages) if max_pages else len(doc)
        for index in range(page_limit):
            page_text = doc[index].get_text("text") or ""
            if page_text.strip():
                pages.append({"page": index + 1, "text": page_text, "source": "pdf_text"})
        doc.close()
        return "\n\n".join(page.get("text", "") for page in pages), pages

    def _ocr_pdf_pages(
        self,
        file_content: bytes,
        max_pages: int,
        warnings: List[str],
        *,
        header_mode: bool = False,
    ) -> List[Dict[str, Any]]:
        if fitz is None:
            warnings.append("PyMuPDF 不可用，无法渲染扫描 PDF")
            return []

        doc = fitz.open(stream=file_content, filetype="pdf")
        pages: List[Dict[str, Any]] = []
        page_limit = min(len(doc), max_pages)
        zoom = 3 if header_mode else 2
        for index in range(page_limit):
            try:
                page = doc[index]
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                image_bytes = pix.tobytes("png")
                page_text = self._ocr_header_image_bytes(image_bytes, index + 1, warnings) if header_mode else self._ocr_image_bytes(image_bytes, warnings)
                pages.append({"page": index + 1, "text": page_text, "source": "ocr"})
            except Exception as e:
                warnings.append(f"第{index + 1}页 OCR 失败: {e}")
        doc.close()
        return pages

    def _ocr_image_bytes(self, image_bytes: bytes, warnings: List[str]) -> str:
        if pytesseract is None:
            warnings.append("pytesseract 不可用，无法 OCR")
            return ""

        try:
            image = Image.open(BytesIO(image_bytes))
            return pytesseract.image_to_string(image, lang="chi_sim+eng") or ""
        except Exception as e:
            warnings.append(f"图片 OCR 失败: {e}")
            return ""

    def _ocr_header_image_bytes(self, image_bytes: bytes, page_number: int, warnings: List[str]) -> str:
        if pytesseract is None:
            warnings.append("pytesseract 不可用，无法 OCR")
            return ""

        try:
            image = Image.open(BytesIO(image_bytes))
        except Exception as e:
            warnings.append(f"第{page_number}页图片打开失败: {e}")
            return ""

        variants = self._build_header_ocr_variants(image)
        parts = []
        for label, variant, psm in variants:
            try:
                text = pytesseract.image_to_string(variant, lang="chi_sim+eng", config=f"--psm {psm}") or ""
            except Exception as e:
                warnings.append(f"第{page_number}页{label} OCR 失败: {e}")
                continue
            text = text.strip()
            if text:
                parts.append(f"【第{page_number}页-{label}】\n{text}")
        return "\n\n".join(parts)

    def _build_header_ocr_variants(self, image: Image.Image) -> List[tuple[str, Image.Image, int]]:
        width, height = image.size
        gray = ImageOps.grayscale(image)
        contrast = ImageEnhance.Contrast(gray).enhance(1.6)
        sharp = contrast.filter(ImageFilter.SHARPEN)

        left = image.crop((0, 0, int(width * 0.56), height))
        left_gray = ImageOps.grayscale(left)
        left_sharp = ImageEnhance.Contrast(left_gray).enhance(1.6).filter(ImageFilter.SHARPEN)

        right = image.crop((int(width * 0.44), 0, width, height))
        right_gray = ImageOps.grayscale(right)
        right_sharp = ImageEnhance.Contrast(right_gray).enhance(1.5).filter(ImageFilter.SHARPEN)

        top = image.crop((0, 0, width, int(height * 0.45)))
        top_gray = ImageOps.grayscale(top)

        cover_parties = image.crop((int(width * 0.12), int(height * 0.35), int(width * 0.9), int(height * 0.68)))
        cover_parties_gray = ImageOps.grayscale(cover_parties)
        cover_parties_sharp = ImageEnhance.Contrast(cover_parties_gray).enhance(1.6).filter(ImageFilter.SHARPEN)

        left_seller = image.crop((int(width * 0.08), int(height * 0.08), int(width * 0.58), int(height * 0.3)))
        left_seller_gray = ImageOps.grayscale(left_seller)
        left_seller_sharp = ImageEnhance.Contrast(left_seller_gray).enhance(1.6).filter(ImageFilter.SHARPEN)

        left_buyer = image.crop((int(width * 0.08), int(height * 0.38), int(width * 0.58), int(height * 0.62)))
        left_buyer_gray = ImageOps.grayscale(left_buyer)
        left_buyer_sharp = ImageEnhance.Contrast(left_buyer_gray).enhance(1.6).filter(ImageFilter.SHARPEN)

        return [
            ("封面-主体", cover_parties_gray, 6),
            ("封面-主体增强", cover_parties_sharp, 6),
            ("主体栏-甲方", left_seller_sharp, 6),
            ("主体栏-甲方稀疏", left_seller_gray, 11),
            ("主体栏-乙方", left_buyer_sharp, 6),
            ("主体栏-乙方稀疏", left_buyer_gray, 11),
            ("整页-段落", sharp, 4),
            ("整页-稀疏", gray, 11),
            ("左栏-主体", left_sharp, 6),
            ("左栏-稀疏", left_gray, 11),
            ("右栏-条款", right_sharp, 11),
            ("页首-封面", top_gray, 6),
        ]

    def _extract_header_info_with_ai(self, text: str, warnings: List[str], filename: str = "") -> Dict[str, Any]:
        if not settings.DEEPSEEK_API_KEY:
            warnings.append("未配置 DeepSeek API Key，跳过扫描件字段结构化")
            return {}

        prompt = f"""
请从以下主合同 OCR 文本中抽取抬头基础字段，只输出合法 JSON，不要输出解释。

输出 JSON schema:
{{
  "parties": {{"party_a": "", "party_b": ""}},
  "sign_date": "YYYY-MM-DD 或空字符串",
  "contract_name": "主合同名称，含【项目】标题则保留完整名称",
  "contract_number_text": "合同编号原文",
  "contract_numbers": ["合同编号1", "合同编号2"],
  "property_location": "房产/厂房位置，尽量不要重复片段",
  "area": "面积，如 13220㎡",
  "evidence": "支撑上述字段的原文片段"
}}

抽取要求:
1. 只能基于 OCR 文本，不要编造文本中没有的信息。
2. OCR 文本来自整页、左右栏、封面主体区等多个区域，可能重复、串栏、错序；主体信息优先参考“封面-主体”“主体栏-甲方”“主体栏-乙方”片段。
3. OCR 可能有错别字、断行、空格错乱，请结合合同语境和文件名纠正明显 OCR 噪声。
   - “山谷/1谷/灰谷/从谷”等在联东项目语境中通常应校正为“U谷”。
   - 公司名只在多个 OCR 片段均指向同一主体时才可做保守校正。
   - 例如“广州联东金池/金洱/金涵实业有限公司”结合封面和主体栏时，可校正为更合理的“广州联东金瀚实业有限公司”。
4. 合同编号、面积、日期、房号必须保守，无法确认就填空字符串。
5. contract_numbers 可用于比对，遇到 ABC-001、002号 可展开为 ABC-001号、ABC-002号。

文件名:
{filename}

OCR 文本:
{self._limit_text(text, 12000)}
""".strip()

        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "你是合同扫描件 OCR 纠错和字段结构化助手。只输出合法 JSON。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }

        try:
            response = requests.post(settings.DEEPSEEK_API_URL, headers=headers, json=payload, timeout=45)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return self._normalize_ai_header_info(json.loads(content), filename=filename)
        except Exception as e:
            warnings.append(f"DeepSeek 扫描件字段结构化失败: {e}")
            return {}

    def _normalize_ai_header_info(self, data: Dict[str, Any], filename: str = "") -> Dict[str, Any]:
        if not isinstance(data, dict):
            return {}

        parties = data.get("parties") if isinstance(data.get("parties"), dict) else {}
        contract_numbers = data.get("contract_numbers") if isinstance(data.get("contract_numbers"), list) else []
        corrected_fields = set()
        raw_contract_name = self._normalize_general(data.get("contract_name") or "")
        contract_name = self._normalize_contract_name_text(raw_contract_name, filename)
        if contract_name and raw_contract_name and contract_name != raw_contract_name:
            corrected_fields.add("contract_name")
        contract_number_text = self._clean_contract_number_text(str(data.get("contract_number_text") or ""))
        repaired_contract_number_text = self._repair_contract_number_text(contract_number_text, filename, contract_name)
        if repaired_contract_number_text and repaired_contract_number_text != contract_number_text:
            corrected_fields.add("contract_number")
        contract_number_text = repaired_contract_number_text
        if not contract_numbers and contract_number_text:
            contract_numbers = [contract_number_text]
        else:
            repaired_numbers = []
            for value in contract_numbers:
                raw_value = str(value)
                repaired_value = self._repair_contract_number_text(raw_value, filename, contract_name)
                if repaired_value != raw_value:
                    corrected_fields.add("contract_number")
                repaired_numbers.append(repaired_value)
            contract_numbers = repaired_numbers

        result = {
            "parties": {
                "party_a": self._list_value(self._clean_party_name(parties.get("party_a") or "")),
                "party_b": self._list_value(self._clean_party_name(parties.get("party_b") or "")),
            },
            "sign_date": self._normalize_date(data.get("sign_date") or ""),
            "contract_name": {"full": contract_name} if contract_name else None,
            "contract_number_text": contract_number_text,
            "contract_numbers": self._expand_ai_contract_numbers(contract_numbers),
            "property_location": self._normalize_general(data.get("property_location") or ""),
            "area": self._normalize_area(data.get("area") or ""),
            "evidence": self._normalize_general(data.get("evidence") or ""),
            "source": "deepseek_ocr_structured",
            "_corrected_fields": sorted(corrected_fields),
        }
        return {key: value for key, value in result.items() if value not in ("", None, [], {})}

    def _expand_ai_contract_numbers(self, values: Sequence[str]) -> List[str]:
        result: List[str] = []
        for value in values:
            result.extend(self._expand_contract_numbers(str(value)))
        return self._dedupe(result)

    def _expand_contract_numbers(self, raw: str) -> List[str]:
        raw = self._normalize_general(raw).strip(" ：:，,。；;")
        raw = re.sub(r"^(合同编号|主合同编号|原合同编号)\s*[：:]", "", raw)
        raw = raw.replace("，", "、").replace(",", "、").replace("；", "、").replace(";", "、")
        raw = re.sub(r"\s+", "", raw)
        if not raw:
            return []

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

    def _clean_party_name(self, value: str) -> str:
        value = self._normalize_general(value)
        value = re.split(r"\s{2,}|授权|签订日期|法定代表人|地址|统一社会信用代码", value)[0]
        if value in {"甲方", "乙方", "/", "（盖章）", "(盖章)"}:
            return ""
        if any(token in value for token in ["盖章", "签字", "签章"]):
            return ""
        return value.strip(" ：:")

    def _clean_contract_number_text(self, value: str) -> str:
        value = self._normalize_general(value)
        value = re.sub(r"^(合同编号|主合同编号|原合同编号)\s*[：:]", "", value)
        return value.strip(" ：:，,。；;")

    def _repair_contract_number_text(self, value: str, filename: str = "", contract_name: str = "") -> str:
        value = self._normalize_general(value)
        filename = self._normalize_general(filename)
        tail_match = re.search(r"20\d{2}[-—－]\d{2,4}", value)
        if not tail_match or "销售" not in filename:
            return value

        tail = tail_match.group(0).replace("—", "-").replace("－", "-")
        project = self._extract_project_prefix(filename, contract_name)
        if not project:
            return value

        repaired = f"{project}-销售-{tail}号"

        normalized_value = value.replace("—", "-").replace("－", "-")
        if normalized_value == repaired or normalized_value.startswith(f"{project}-销售"):
            return value

        # 只在 OCR 前缀明显残缺/乱码时用文件名中的项目名补齐，避免覆盖完整编号。
        prefix = normalized_value[:tail_match.start()]
        if len(prefix) < 8 or not ("联东" in prefix and "销售" in prefix):
            return repaired
        return value

    def _normalize_contract_name_text(self, value: str, filename: str = "") -> str:
        value = self._normalize_general(value)
        filename = self._normalize_general(filename)
        if not value:
            return value
        value = value.replace("山谷", "U谷").replace("1谷", "U谷").replace("灰谷", "U谷").replace("从谷", "U谷")
        if "联东U谷" in filename and value.startswith("联东U谷") and "企业港" in value and "广州" not in value:
            project = self._extract_project_prefix(filename, value)
            if project:
                value = re.sub(r"^联东U谷[^楼合]*企业港", project, value)
        return value

    def _extract_project_prefix(self, filename: str = "", contract_name: str = "") -> str:
        candidates = [self._normalize_general(contract_name), self._normalize_general(filename)]
        for candidate in candidates:
            candidate = candidate.replace("山谷", "U谷").replace("1谷", "U谷").replace("灰谷", "U谷").replace("从谷", "U谷")
            match = re.search(r"(联东\s*U\s*谷[-—－][\u4e00-\u9fffA-Za-z0-9]+[-—－][\u4e00-\u9fffA-Za-z0-9]+)", candidate, re.IGNORECASE)
            if match:
                return re.sub(r"\s+", "", match.group(1)).replace("—", "-").replace("－", "-")

            match = re.search(r"(联东\s*U\s*谷[-—－]?[\u4e00-\u9fffA-Za-z0-9]*?企业港)", candidate, re.IGNORECASE)
            if match:
                project = re.sub(r"\s+", "", match.group(1)).replace("—", "-").replace("－", "-")
                project = project.replace("联东U谷", "联东U谷-")
                project = re.sub(r"-+", "-", project)
                return project
        return ""

    def _normalize_date(self, value: str) -> str:
        value = self._normalize_general(value)
        match = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", value)
        if not match:
            match = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", value)
        if not match:
            return value
        year, month, day = match.groups()
        return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"

    def _normalize_area(self, value: str) -> str:
        match = re.search(r"\d+(?:\.\d+)?", str(value or ""))
        if not match:
            return ""
        number = float(match.group(0))
        return f"{number:g}㎡"

    def _normalize_general(self, value: str) -> str:
        value = unicodedata.normalize("NFKC", str(value or ""))
        return re.sub(r"\s+", " ", value).strip()

    def _compact(self, value: str) -> str:
        return re.sub(r"\s+", "", value or "")

    def _limit_text(self, value: str, max_length: int) -> str:
        value = value or ""
        if len(value) <= max_length:
            return value
        return value[:max_length] + "\n...[内容已截断]"

    def _list_value(self, value: str) -> List[str]:
        return [value] if value else []

    def _first(self, values: Any) -> str:
        if isinstance(values, list):
            return values[0] if values else ""
        return values or ""

    def _dedupe(self, values: Sequence[str]) -> List[str]:
        result = []
        seen = set()
        for value in values:
            key = self._normalize_general(value)
            if key and key not in seen:
                seen.add(key)
                result.append(value)
        return result


document_intelligence = DocumentIntelligenceService()
