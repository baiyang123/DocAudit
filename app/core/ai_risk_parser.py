import json
import re
from typing import Any, Dict, List


LEVEL_PATTERN = re.compile(r"(高|中|低)")


def normalize_level(value: str) -> str:
    match = LEVEL_PATTERN.search(value or "")
    return match.group(1) if match else "中"


def _clean(value: str) -> str:
    return (value or "").replace("**", "").replace("`", "").strip(" -*\t\r\n")


def _parse_json_payload(text: str) -> List[Dict[str, Any]]:
    if not text:
        return []
    candidates = [text.strip()]
    fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text)
    candidates.extend(part.strip() for part in fenced)
    object_match = re.search(r"\{[\s\S]*\}", text)
    array_match = re.search(r"\[[\s\S]*\]", text)
    if object_match:
        candidates.append(object_match.group(0))
    if array_match:
        candidates.append(array_match.group(0))

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except Exception:
            continue
        if isinstance(data, dict):
            items = data.get("risks") or data.get("issues") or data.get("data") or []
            return items if isinstance(items, list) else []
        if isinstance(data, list):
            return data
    return []


def parse_ai_risks(text: str) -> List[Dict[str, Any]]:
    structured = _parse_json_payload(text)
    if structured:
        risks = []
        for idx, item in enumerate(structured):
            if not isinstance(item, dict):
                continue
            clause = _clean(item.get("clause") or item.get("original_text") or item.get("related_clause") or "")
            risks.append({
                "id": item.get("id") or f"ai-{idx + 1}",
                "title": _clean(item.get("title") or item.get("type") or f"AI风险 {idx + 1}"),
                "level": normalize_level(str(item.get("level") or item.get("risk_level") or "")),
                "description": _clean(item.get("description") or item.get("message") or item.get("risk") or ""),
                "suggestion": _clean(item.get("suggestion") or item.get("advice") or ""),
                "source": _clean(item.get("source") or "AI分析"),
                "clause": clause,
            })
        return risks

    risks: List[Dict[str, Any]] = []
    current: Dict[str, Any] | None = None
    field = None
    risk_counter = 0

    for raw_line in (text or "").splitlines():
        line = _clean(raw_line)
        if not line:
            continue
        if re.search(r"总体审核意见|审核意见总结", line):
            break

        numbered = re.match(r"^\d+\.\s*(.*)", line)
        if numbered and ("风险" in line or "等级" in line or "来源" in line):
            line = numbered.group(1)

        level_match = re.search(r"风险等级[：:]?\s*【?([高中低])】?", line)
        source_line = re.search(r"风险来源[：:]\s*(.+?)(?:\s*\|\s*涉及条款[：:]\s*(.+))?$", line)
        # 兜底：带编号的行中直接包含【高/中/低】
        inline_level = re.search(r"【([高中低])】", line)

        if level_match or source_line or (numbered and inline_level):
            level = normalize_level(level_match.group(1) if level_match else (inline_level.group(1) if inline_level else line))
            risk_counter += 1
            current = {
                "id": f"ai-{risk_counter}",
                "title": f"AI风险 {risk_counter}",
                "level": level,
                "description": "",
                "suggestion": "",
                "source": _clean(source_line.group(1)) if source_line else "AI分析",
                "clause": _clean(source_line.group(2)) if source_line and source_line.group(2) else "",
            }
            risks.append(current)
            field = None
            continue

        if current is None:
            continue

        matched_field = re.match(r"^(法律依据|涉及条款|风险描述|修改建议|建议)[：:]\s*(.*)", line)
        if matched_field:
            name, value = matched_field.group(1), _clean(matched_field.group(2))
            if name == "涉及条款":
                current["clause"] = value
                field = "clause"
            elif name == "风险描述":
                current["description"] = value
                field = "description"
            elif name in ("修改建议", "建议"):
                current["suggestion"] = value
                field = "suggestion"
            else:
                field = None
            continue

        if field in ("clause", "description", "suggestion"):
            current[field] = (current.get(field, "") + "\n" + line).strip()

    # 过滤并重新编号，确保连续
    valid_risks = [risk for risk in risks if risk.get("description") or risk.get("clause") or risk.get("suggestion")]
    for i, risk in enumerate(valid_risks):
        risk["id"] = f"ai-{i + 1}"
        risk["title"] = f"AI风险 {i + 1}"
    return valid_risks
