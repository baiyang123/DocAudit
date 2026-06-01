# blank_detector_v3.py
"""
空白项检测 V3 - 两层AI判空
第一层AI：扫描文档，找出所有可能的空白项
第二层AI：审核候选项，判断是否真的需要填写
"""
import re
import json
from typing import List, Dict, Any
from document_parser import extract_contract_with_tables
from config import DEEPSEEK_API_KEY, DEEPSEEK_API_URL
import requests


class BlankDetectorV3:
    """空白项检测器 V3 - 两层AI判空"""

    def __init__(self):
        self.api_url = DEEPSEEK_API_URL
        self.api_key = DEEPSEEK_API_KEY

    def _call_ai(self, prompt: str, system_msg: str = None, use_json: bool = True) -> str:
        """调用AI API"""
        if not self.api_key:
            raise Exception("API Key未配置")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        messages = []
        if system_msg:
            messages.append({"role": "system", "content": system_msg})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": "deepseek-chat",
            "messages": messages,
            "temperature": 0.0,
        }

        if use_json:
            payload["response_format"] = {"type": "json_object"}

        response = requests.post(self.api_url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"].strip()

    def detect_candidates(self, content: bytes, filename: str) -> List[Dict[str, Any]]:
        """
        第一层AI：扫描文档，找出所有可能的空白项
        """
        print(f"[判空V3-第一层] 开始扫描空白项: {filename}")

        # 提取文档内容
        extracted = extract_contract_with_tables(content, filename)
        text = extracted["text"]
        tables = extracted["tables"]

        # 限制文本长度，避免token过多
        max_text_length = 6000
        if len(text) > max_text_length:
            text = text[:max_text_length] + "\n...(内容过长，已截取)"

        # 构建提示词
        prompt = f"""
你是一位资深的合同审核专家，现在需要扫描合同文档，找出所有可能需要填写但未填写的空白项。

【任务】
仔细阅读以下合同内容，找出所有可能需要填写但目前未填写的项目。

【空白项可能的形式】
1. 完全空白：只有字段名没有内容，如"合同编号："后面什么都没有
2. 占位符：XXX填写删除、XXXXXX、_____、（待填写）、[ ]等
3. 大量空格：字段名后面有大量空格但内容很少，如"项目地址：              "
4. 不完整值：只有单位没有数值，如"岁以下"、"元/月"（缺少数额）
5. 表格空单元格：表格中的空行或空单元格

【重要】
- 宁可多找，不要漏掉
- 如果不确定某个地方是否需要填写，也标注出来
- 对于表格附件，要仔细检查每个字段

【合同内容】
{text}

【输出格式】
请以JSON数组格式返回，只返回JSON，不要其他内容：
[
  {{
    "field": "字段名称",
    "position": "位置描述（如第几行、哪个表格）",
    "current": "当前内容（如空值、占位符等）",
    "reason": "为什么认为这是空白项"
  }},
  ...
]

如果没有发现空白项，返回空数组：[]
"""

        system_msg = "你是一个专业的合同审核助手，擅长识别合同中需要填写但未填写的空白项。请仔细扫描文档，找出所有可能的空白项。"

        try:
            response = self._call_ai(prompt, system_msg, use_json=True)
            candidates = json.loads(response)

            # 确保返回的是列表
            if isinstance(candidates, dict):
                candidates = [candidates]
            elif not isinstance(candidates, list):
                candidates = []

            print(f"[判空V3-第一层] 扫描完成，发现 {len(candidates)} 个候选项")
            return candidates

        except Exception as e:
            print(f"[判空V3-第一层] 扫描失败: {e}")
            return []

    def verify_candidates(self, candidates: List[Dict], contract_text: str, contract_type: str = "") -> List[Dict[str, Any]]:
        """
        第二层AI：审核候选项，判断是否真的需要填写
        """
        if not candidates:
            return []

        print(f"[判空V3-第二层] 开始审核 {len(candidates)} 个候选项")

        # 限制候选项数量
        if len(candidates) > 30:
            candidates = candidates[:30]
            print(f"[判空V3-第二层] 候选项过多，只取前30个")

        # 构建候选项列表文本
        candidates_text = "\n".join([
            f"{i+1}. 字段：{c.get('field', '未知')} | 位置：{c.get('position', '')} | 当前：{c.get('current', '')[:30]} | 原因：{c.get('reason', '')}"
            for i, c in enumerate(candidates)
        ])

        # 限制合同文本长度
        max_contract_length = 4000
        if len(contract_text) > max_contract_length:
            contract_text = contract_text[:max_contract_length] + "\n...(内容过长，已截取)"

        prompt = f"""
你是一位资深的合同审核专家，现在需要审核以下"候选空白项"，判断哪些是真正需要填写的核心字段。

【合同类型】
{contract_type if contract_type else "通用合同"}

【候选空白项列表】
{candidates_text}

【审核标准】
**需要填写的核心字段**：
1. 合同效力要素：合同编号、签署日期、当事人名称（甲方乙方）
2. 法律必备条款：服务期限、服务内容、费用金额、违约责任
3. 业务关键信息：项目地址、服务标准、具体数量
4. 人员要求：年龄、资质、证书等具体要求

**可以忽略的**：
1. 备注栏、说明栏、补充条款区域
2. 表头、标题等描述性文字
3. 明确标注"可选"、"无需填写"的项目
4. 只有占位符但合同正文已有约定值的
5. 表格中的分隔线、说明文字

【任务】
请仔细审核以上候选项，只保留真正需要填写的核心字段。

【输出格式】
请以JSON数组格式返回，只返回需要填写的候选项索引：
[0, 2, 5, ...]

如果所有候选项都不需要填写，返回空数组：[]
"""

        system_msg = "你是一个专业的合同审核助手，擅长判断哪些空白项是真正需要填写的核心字段。请严格审核，只保留必须填写的重要字段。"

        try:
            response = self._call_ai(prompt, system_msg, use_json=True)
            indices = json.loads(response)

            # 确保返回的是列表
            if not isinstance(indices, list):
                indices = []

            # 根据索引筛选候选项
            verified_blanks = [candidates[i] for i in indices if i < len(candidates)]

            print(f"[判空V3-第二层] 审核完成，保留 {len(verified_blanks)} 个空白项")
            return verified_blanks

        except Exception as e:
            print(f"[判空V3-第二层] 审核失败: {e}，返回全部候选项")
            return candidates

    def detect(self, content: bytes, filename: str, contract_type: str = "") -> Dict[str, Any]:
        """
        完整的两层AI判空流程
        """
        # 第一层：AI扫描，找出候选项
        candidates = self.detect_candidates(content, filename)

        # 提取合同文本供第二层使用
        from document_parser import extract_contract_text
        contract_text = extract_contract_text(content, filename)

        # 第二层：AI审核，确认真正的空白项
        verified_blanks = self.verify_candidates(candidates, contract_text, contract_type)

        # 添加置信度和来源标记
        for blank in verified_blanks:
            blank['confidence'] = '高'
            blank['source'] = 'ai_two_layer'

        return {
            "total": len(verified_blanks),
            "blanks": verified_blanks
        }


# 全局实例
blank_detector_v3 = BlankDetectorV3()
