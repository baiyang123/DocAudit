# rules.py
# 规则审核引擎 - 用于在 LLM 审核之前进行规则匹配审核

import re
import json
import os
from typing import List, Dict, Any
from app.parsers.audit_locations import attach_docx_location

class Rule:
    """规则类"""
    def __init__(
        self,
        id: str,
        name: str,
        pattern: str,
        level: str,
        description: str,
        suggestion: str,
        excel_reference: str = None,
        patterns: List[str] = None,
        **metadata
    ):
        self.id = id
        self.name = name
        self.pattern = pattern
        self.patterns = [p for p in (patterns or []) if p]
        if pattern and pattern not in self.patterns:
            self.patterns.insert(0, pattern)
        self.level = level  # 高/中/低
        self.description = description
        self.suggestion = suggestion
        self.excel_reference = excel_reference  # Excel规范中的对应项
        self.metadata = metadata

    def match(self, text: str) -> bool:
        """检查文本是否匹配规则"""
        return any(self._search(pattern, text) for pattern in self.patterns)

    def get_matched_content(self, text: str) -> str:
        """获取匹配到的文本内容，用于定位"""
        for pattern in self.patterns:
            matched = self._matched_content(pattern, text)
            if matched:
                return matched
        return None

    def _search(self, pattern: str, text: str) -> bool:
        try:
            return bool(pattern and re.search(pattern, text, re.IGNORECASE))
        except re.error:
            return False

    def _matched_content(self, pattern: str, text: str) -> str:
        try:
            match = re.search(pattern, text, re.IGNORECASE)
        except re.error:
            return None
        if not match:
            return None
        matched = match.group(0) if match.groups() == () else match.group(1) if match.lastindex else match.group(0)
        if len(matched) > 50:
            matched = matched[:50]
        return matched.strip()

    def to_result(self, matched_content: str = None) -> Dict[str, Any]:
        result = {
            "id": self.id,
            "name": self.name,
            "level": self.level,
            "description": self.description,
            "suggestion": self.suggestion,
            "matched_content": matched_content
        }
        if self.excel_reference:
            result["excel_reference"] = self.excel_reference
        for key, value in self.metadata.items():
            if value not in (None, "", []):
                result[key] = value
        result["source"] = "系统规则"
        return result


def load_rules_from_file(file_path: str) -> List[Rule]:
    """从 JSON 文件加载规则"""
    rules = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            config = json.load(f)

        category = config.get('category', '未知')
        print(f"[规则引擎] 从文件加载规则: {category}")

        for rule_config in config.get('rules', []):
            if rule_config.get('enabled') is False:
                continue
            rule = Rule(
                id=rule_config.get('id', ''),
                name=rule_config.get('name', ''),
                pattern=rule_config.get('pattern', ''),
                patterns=rule_config.get('patterns', []),
                level=rule_config.get('level', '中'),
                description=rule_config.get('description', ''),
                suggestion=rule_config.get('suggestion', ''),
                excel_reference=rule_config.get('excel_reference', ''),
                contract_type=rule_config.get('contract_type', ''),
                suggestion_source=rule_config.get('suggestion_source', ''),
                reference_text=rule_config.get('reference_text', ''),
                reference_marker=rule_config.get('reference_marker', ''),
                reference_placeholders=rule_config.get('reference_placeholders', []),
                approvers=rule_config.get('approvers', ''),
                review_point_raw=rule_config.get('review_point_raw', ''),
                source_row=rule_config.get('source_row'),
                source_serial=rule_config.get('source_serial'),
                stage=rule_config.get('stage', ''),
                rule_category=category
            )
            rules.append(rule)

        print(f"[规则引擎] 从 {file_path} 加载了 {len(rules)} 条规则")
        return rules
    except FileNotFoundError:
        print(f"[规则引擎] 文件不存在: {file_path}")
        return []
    except json.JSONDecodeError as e:
        print(f"[规则引擎] JSON 解析错误: {e}")
        return []
    except Exception as e:
        print(f"[规则引擎] 加载规则出错: {e}")
        return []


def get_rules_dir() -> str:
    """获取规则目录路径"""
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    return os.path.join(project_root, 'rules')


def load_rule_file_configs(include_default: bool = True) -> List[Dict[str, Any]]:
    """读取 rules 目录下的规则文件配置。"""
    configs = []
    rules_dir = get_rules_dir()
    if not os.path.isdir(rules_dir):
        return configs

    for filename in sorted(os.listdir(rules_dir)):
        if not filename.endswith('.json'):
            continue
        file_path = os.path.join(rules_dir, filename)
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except Exception as e:
            print(f"[规则引擎] 跳过无法读取的规则文件 {file_path}: {e}")
            continue

        category = config.get('category') or os.path.splitext(filename)[0]
        if not include_default and category == '通用':
            continue
        rules = config.get('rules', [])
        enabled_rules = [rule for rule in rules if rule.get('enabled') is not False]
        configs.append({
            "id": category,
            "name": category,
            "category": category,
            "description": config.get('description', ''),
            "filename": filename,
            "rule_count": len(enabled_rules),
            "total_rule_count": len(rules),
            "rules": rules,
        })

    return configs


def list_rule_categories() -> List[Dict[str, Any]]:
    """返回前端可选/可展示的业务规则分类。"""
    categories = []
    for config in load_rule_file_configs(include_default=False):
        categories.append({
            "id": config["category"],
            "name": config["category"],
            "description": config.get("description", ""),
            "filename": config.get("filename", ""),
            "rule_count": config.get("rule_count", 0),
            "total_rule_count": config.get("total_rule_count", 0),
        })
    return categories


def find_rule_file_by_category(rules_dir: str, category: str) -> str:
    """按 JSON 文件中的 category 字段兜底查找规则文件。"""
    for config in load_rule_file_configs(include_default=True):
        if config.get('category') == category:
            return config.get('filename')
    return None


def _literal_keywords_from_pattern(pattern: str) -> List[str]:
    parts = re.split(r"[|().*+?\[\]{}\\^$]+", pattern or "")
    return [part for part in parts if len(part) >= 2 and not part.isdigit()]


def _category_aliases(category: str) -> List[str]:
    aliases = [category]
    simplified = category
    for suffix in ("合同补充协议", "补充协议", "合同", "协议", "类"):
        simplified = simplified.replace(suffix, "")
    for part in re.split(r"[/、\s]+", simplified):
        if len(part) >= 2:
            aliases.append(part)
    return list(dict.fromkeys(aliases))


def infer_rule_category(text: str, filename: str = "") -> Dict[str, Any]:
    """基于规则文件动态推断合同规则分类。"""
    source = f"{filename}\n{text[:8000]}"
    candidates = []

    for config in load_rule_file_configs(include_default=False):
        category = config["category"]
        score = 0
        reasons = []

        for alias in _category_aliases(category):
            count = source.count(alias)
            if count:
                gain = min(count * 12, 36)
                score += gain
                reasons.append(f"文本包含“{alias}”")

        matched_rule_names = []
        matched_patterns = 0
        for rule in config.get("rules", []):
            rule_name = rule.get("name", "")
            if rule_name and rule_name != "/" and rule_name in source:
                score += 8
                matched_rule_names.append(rule_name)

            for pattern in [rule.get("pattern", "")] + rule.get("patterns", []):
                if not pattern:
                    continue
                try:
                    if re.search(pattern, source, re.IGNORECASE):
                        score += 4
                        matched_patterns += 1
                        break
                except re.error:
                    for keyword in _literal_keywords_from_pattern(pattern):
                        if keyword in source:
                            score += 2
                            matched_patterns += 1
                            break

        if matched_rule_names:
            names = "、".join(matched_rule_names[:3])
            reasons.append(f"命中规则名称：{names}")
        if matched_patterns:
            reasons.append(f"命中 {matched_patterns} 条规则关键词")

        candidates.append({
            "category": category,
            "name": category,
            "score": score,
            "reasons": reasons[:4],
            "rule_count": config.get("rule_count", 0),
        })

    candidates.sort(key=lambda item: item["score"], reverse=True)
    top = candidates[0] if candidates else None
    second_score = candidates[1]["score"] if len(candidates) > 1 else 0

    confidence = 0.0
    if top and top["score"] > 0:
        lead = top["score"] - second_score
        if top["score"] >= 40 and lead >= 12:
            confidence = 0.92
        elif top["score"] >= 24 and lead >= 6:
            confidence = 0.78
        elif top["score"] >= 12:
            confidence = 0.62
        else:
            confidence = 0.48

    return {
        "category": top["category"] if top and confidence >= 0.48 else None,
        "confidence": confidence,
        "candidates": candidates[:5],
        "reasons": top["reasons"] if top else [],
    }


def load_rules_by_category(category: str = None) -> List[Rule]:
    """
    根据合同分类加载规则

    Args:
        category: 合同分类名称，来自 rules 目录 JSON 的 category 字段
                 如果为 None，只返回默认规则

    Returns:
        规则列表（默认规则 + 分类规则）
    """
    rules = []

    # 1. 加载默认规则
    rules_dir = get_rules_dir()
    default_rules_path = os.path.join(rules_dir, 'default.json')
    rules.extend(load_rules_from_file(default_rules_path))

    # 2. 如果指定了分类，加载分类规则
    if category:
        # 少量旧别名保留兼容，主路径按 rules/*.json 中的 category 动态匹配。
        category_map = {
            '厂房定制/销售合同补充协议': '厂房定制销售合同补充协议.json',
            '厂房定制销售合同补充协议': '厂房定制销售合同补充协议.json',
            '厂房租赁合同补充协议': '厂房租赁合同补充协议.json',
            '物业类': '物业类.json',
            '保安类': '保安类.json',
            '厂房销售合同': '厂房定制销售合同补充协议.json',
            '厂房定制合同': '厂房定制销售合同补充协议.json',
            '厂房租赁合同': '厂房租赁合同补充协议.json',
            '物业服务合同': '物业类.json',
            '保安服务合同': '保安类.json'
        }

        category_file = category_map.get(category) or find_rule_file_by_category(rules_dir, category)
        if category_file:
            category_rules_path = os.path.join(rules_dir, category_file)
            category_rules = load_rules_from_file(category_rules_path)
            rules.extend(category_rules)

    print(f"[规则引擎] 总共加载 {len(rules)} 条规则（分类: {category or '默认'}）")
    return rules


def run_rule_audit(text: str, rules: List[Rule] = None, category: str = None, file_content: bytes = None, filename: str = None) -> List[Dict[str, Any]]:
    """
    执行规则审核

    Args:
        text: 合同文本
        rules: 自定义规则列表（可选，如果提供则使用此列表）
        category: 合同分类（可选，用于加载分类规则）

    Returns:
        审核结果列表
    """
    if rules is None:
        # 如果没有提供规则，根据分类加载
        rules = load_rules_by_category(category)

    results = []
    for rule in rules:
        if rule.match(text):
            matched_content = rule.get_matched_content(text)
            result = rule.to_result(matched_content)
            if file_content and filename and matched_content:
                attach_docx_location(result, file_content, filename, "matched_content")
            results.append(result)

    print(f"[规则引擎] 规则审核完成，发现 {len(results)} 个问题")
    return results
