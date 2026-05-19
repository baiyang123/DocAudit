# rules.py
# 规则审核引擎 - 用于在 LLM 审核之前进行规则匹配审核

import re
from typing import List, Dict, Any

class Rule:
    """规则类"""
    def __init__(self, id: str, name: str, pattern: str, level: str, description: str, suggestion: str):
        self.id = id
        self.name = name
        self.pattern = pattern
        self.level = level  # 高/中/低
        self.description = description
        self.suggestion = suggestion
    
    def match(self, text: str) -> bool:
        """检查文本是否匹配规则"""
        try:
            return bool(re.search(self.pattern, text, re.IGNORECASE))
        except:
            return False

# 默认规则库
DEFAULT_RULES = [
    Rule(
        id="R001",
        name="租金涨幅过高",
        pattern=r"租金涨幅.*[1-9]\d*%",
        level="高",
        description="合同中租金涨幅超过联东园区常规标准（通常不超过5%）",
        suggestion="建议将租金涨幅调整至5%以内，或与联东标准核对"
    ),
    Rule(
        id="R002",
        name="缺少违约责任条款",
        pattern=r"(?<!违约)(?<!承担).*(违约金|违约责任|赔偿责任)",
        level="高",
        description="合同中未明确约定违约责任和赔偿条款",
        suggestion="建议增加明确的违约责任条款，包括违约金比例和赔偿方式"
    ),
    Rule(
        id="R003",
        name="缺少争议解决条款",
        pattern=r"争议解决|诉讼|仲裁|管辖法院",
        level="高",
        description="合同中缺少争议解决方式的约定",
        suggestion="建议明确约定争议解决方式，如诉讼或仲裁"
    ),
    Rule(
        id="R004",
        name="物业费异常",
        pattern=r"物业费.*[1-9]\d*\.?\d*元",
        level="中",
        description="物业费标准可能与联东园区标准不符",
        suggestion="建议核对联东园区标准物业费，确保费用合理"
    ),
    Rule(
        id="R005",
        name="合同期限过长",
        pattern=r"租赁期限.*([3-9]年|[1-9]\d+年)",
        level="中",
        description="租赁期限超过常规范围（通常不超过3年）",
        suggestion="建议将租赁期限调整至合理范围，或约定灵活的解约条款"
    ),
    Rule(
        id="R006",
        name="转租限制不明确",
        pattern=r"转租|转让",
        level="中",
        description="合同中转租条款不明确或限制过严",
        suggestion="建议明确转租需经联东书面同意，并约定相关条件"
    ),
    Rule(
        id="R007",
        name="押金过高",
        pattern=r"(押金|保证金).*[3-9]\d*元|(押金|保证金).*[2-9]个月",
        level="低",
        description="押金金额可能过高",
        suggestion="建议押金不超过2个月租金或物业费标准"
    ),
    Rule(
        id="R008",
        name="缺少保密条款",
        pattern=r"保密|保密义务|商业秘密",
        level="低",
        description="合同中缺少保密条款",
        suggestion="建议增加保密条款，保护双方商业秘密"
    ),
    Rule(
        id="R009",
        name="装修条款不明确",
        pattern=r"装修|装饰",
        level="低",
        description="装修相关条款约定不明确",
        suggestion="建议明确装修审批流程和恢复原状要求"
    ),
    Rule(
        id="R010",
        name="保险责任未约定",
        pattern=r"保险|投保",
        level="低",
        description="合同中未约定保险责任",
        suggestion="建议明确双方保险责任，降低风险"
    )
]

def load_rules(config_path: str = None) -> List[Rule]:
    """加载规则配置"""
    # 可以从文件或数据库加载自定义规则
    # 目前使用默认规则
    print(f"[规则引擎] 加载规则，共 {len(DEFAULT_RULES)} 条规则")
    return DEFAULT_RULES

def run_rule_audit(text: str, rules: List[Rule] = None) -> List[Dict[str, Any]]:
    """执行规则审核"""
    if rules is None:
        rules = DEFAULT_RULES
    
    results = []
    for rule in rules:
        if rule.match(text):
            results.append({
                "id": rule.id,
                "name": rule.name,
                "level": rule.level,
                "description": rule.description,
                "suggestion": rule.suggestion
            })
    
    print(f"[规则引擎] 规则审核完成，发现 {len(results)} 个问题")
    return results
