# rules.py
# 规则审核引擎 - 用于在 LLM 审核之前进行规则匹配审核

import re
import json
import os
from typing import List, Dict, Any
from app.parsers.audit_locations import attach_docx_location

class Rule:
    """规则类"""
    def __init__(self, id: str, name: str, pattern: str, level: str, description: str, suggestion: str, excel_reference: str = None):
        self.id = id
        self.name = name
        self.pattern = pattern
        self.level = level  # 高/中/低
        self.description = description
        self.suggestion = suggestion
        self.excel_reference = excel_reference  # Excel规范中的对应项

    def match(self, text: str) -> bool:
        """检查文本是否匹配规则"""
        try:
            return bool(re.search(self.pattern, text, re.IGNORECASE))
        except:
            return False

    def get_matched_content(self, text: str) -> str:
        """获取匹配到的文本内容，用于定位"""
        try:
            match = re.search(self.pattern, text, re.IGNORECASE)
            if match:
                # 返回匹配到的文本，最多50个字符
                matched = match.group(0) if match.groups() == () else match.group(1) if match.lastindex else match.group(0)
                # 限制长度
                if len(matched) > 50:
                    matched = matched[:50]
                return matched.strip()
        except:
            pass
        return None


def load_rules_from_file(file_path: str) -> List[Rule]:
    """从 JSON 文件加载规则"""
    rules = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            config = json.load(f)

        category = config.get('category', '未知')
        print(f"[规则引擎] 从文件加载规则: {category}")

        for rule_config in config.get('rules', []):
            rule = Rule(
                id=rule_config.get('id', ''),
                name=rule_config.get('name', ''),
                pattern=rule_config.get('pattern', ''),
                level=rule_config.get('level', '中'),
                description=rule_config.get('description', ''),
                suggestion=rule_config.get('suggestion', ''),
                excel_reference=rule_config.get('excel_reference', '')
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


def load_rules_by_category(category: str = None) -> List[Rule]:
    """
    根据合同分类加载规则

    Args:
        category: 合同分类名称，如 "厂房定制类"、"物业类"、"保安类"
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
        # 映射分类名称到文件名
        category_map = {
            '厂房定制类': '厂房定制类.json',
            '物业类': '物业类.json',
            '保安类': '保安类.json',
            '厂房类': '厂房定制类.json',  # 别名
            '物业服务合同': '物业类.json',
            '保安服务合同': '保安类.json'
        }

        category_file = category_map.get(category)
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
            result = {
                "id": rule.id,
                "name": rule.name,
                "level": rule.level,
                "description": rule.description,
                "suggestion": rule.suggestion,
                "matched_content": matched_content  # 添加匹配到的内容
            }
            # 添加excel_reference字段（如果存在）
            if hasattr(rule, 'excel_reference') and rule.excel_reference:
                result["excel_reference"] = rule.excel_reference
            result["source"] = "系统规则"
            if file_content and filename and matched_content:
                attach_docx_location(result, file_content, filename, "matched_content")
            results.append(result)

    print(f"[规则引擎] 规则审核完成，发现 {len(results)} 个问题")
    return results
