# company_validator.py
"""
公司名称验证器 - 从合同中提取甲乙方信息并与天眼查数据比对
"""
import re
from typing import Dict, Any, List, Optional
from docx import Document
from io import BytesIO

from app.services.tianyancha_client import TianyanchaClient


class CompanyValidator:
    """公司名称验证器 - 验证合同主体的公司名称"""

    # 联东相关公司名称（不需要验证的公司）
    LIANDONG_COMPANIES = [
        "联东", "北京联东投资股份有限公司", "联东集团",
        "联东投资", "联东U谷", "联东物业"
    ]

    DISHONEST_WARNING_CODES = {
        300005: "天眼查失信人接口未开通或无权限访问",
        300006: "天眼查账户余额不足，无法查询失信人信息",
        300007: "天眼查失信人接口剩余次数不足",
        300011: "当前IP无权限访问天眼查失信人接口",
    }

    def __init__(self, api_token: str = None):
        """
        初始化验证器

        Args:
            api_token: 天眼查API Token
        """
        self.client = TianyanchaClient(api_token)

    def extract_party_info(self, doc: Document) -> List[Dict[str, Any]]:
        """
        从合同文档中提取甲乙方信息

        Args:
            doc: Word文档对象

        Returns:
            甲乙方信息列表 [{"type": "甲方/乙方", "name": "公司名称", "location": "位置"}, ...]
        """
        parties = []

        # 在合同前几页中查找甲乙方信息（通常���开头）
        max_paras = min(150, len(doc.paragraphs))

        party_label = r'(?:甲方|乙方|委托方|受托方|出租方|出租人|承租方|承租人|租受人|发包方|承包方)(?:[（(][^）)]*[）)])?'
        party_patterns = [
            rf'({party_label})[：:]\s*(.+?)(?=\s*{party_label}[：:]|[\n\r，,。.]|$)',
        ]

        for i, para in enumerate(doc.paragraphs[:max_paras]):
            text = para.text.strip()
            if not text or len(text) < 5:
                continue

            # 匹配甲乙方模式
            for pattern in party_patterns:
                matches = re.finditer(pattern, text)
                for match in matches:
                    party_type = match.group(1).strip()
                    company_name = match.group(2).strip()

                    # 清理公司名称
                    company_name = self._clean_company_name(company_name)

                    if company_name and len(company_name) > 2 and self._looks_like_company_name(company_name):
                        parties.append({
                            "type": party_type,
                            "name": company_name,
                            "location": f"第{i+1}段"
                        })

        # 从表格中提取（很多合同在表格中填写甲乙方信息）
        if doc.tables:
            for table_idx, table in enumerate(doc.tables[:10]):
                for row_idx, row in enumerate(table.rows):
                    for cell_idx, cell in enumerate(row.cells):
                        text = cell.text.strip()

                        # 查找包含"甲方"、"乙方"的单元格
                        # 但排除过长的描述性文字（甲乙方声明通常很短）
                        if ("甲方" in text or "乙方" in text) and len(text) < 120:
                            party_type = "甲方" if "甲方" in text else "乙方"
                            company_name = None
                            location = f"表格{table_idx+1}行{row_idx+1}"

                            # 1. 先尝试从当前单元格提取
                            company_name = self._extract_name_from_cell(text)
                            if company_name and not self._looks_like_company_name(company_name):
                                company_name = None

                            # 2. 如果当前单元格没有，尝试从相邻单元格（右侧）提取
                            if not company_name and cell_idx + 1 < len(row.cells):
                                next_cell_text = row.cells[cell_idx + 1].text.strip()
                                if next_cell_text and len(next_cell_text) > 2:
                                    cleaned = self._clean_company_name(next_cell_text)
                                    if self._looks_like_company_name(cleaned):
                                        company_name = cleaned
                                        location = f"表格{table_idx+1}行{row_idx+1}列{cell_idx+2}"

                            # 3. 如果还是没有，检查整个行
                            if not company_name:
                                for col_idx, row_cell in enumerate(row.cells):
                                    if col_idx == cell_idx:
                                        continue
                                    cell_text = row_cell.text.strip()
                                    if cell_text and len(cell_text) > 2 and "甲方" not in cell_text and "乙方" not in cell_text:
                                        cleaned = self._clean_company_name(cell_text)
                                        if cleaned and len(cleaned) > 3 and self._looks_like_company_name(cleaned):
                                            company_name = cleaned
                                            location = f"表格{table_idx+1}行{row_idx+1}列{col_idx+1}"
                                            break

                            if company_name:
                                parties.append({
                                    "type": party_type,
                                    "name": company_name,
                                    "location": location
                                })

        # 去重（按公司名去重，同一公司只保留第一次出现）
        seen = set()
        unique_parties = []
        for party in parties:
            name = party.get('name', '')
            # 清理括号内容后再比较，如"联东科技有限公司（盖章）"等同于"联东科技有限公司"
            clean_key = re.sub(r'[（(][^）)]*[）)]', '', name).strip()
            if clean_key not in seen:
                seen.add(clean_key)
                unique_parties.append(party)

        print(f"[公司验证] 提取到 {len(unique_parties)} 个合同主体")
        return unique_parties

    def extract_party_info_from_text(self, text: str) -> List[Dict[str, Any]]:
        """
        从纯文本中提取甲乙方信息

        Args:
            text: 合同文本

        Returns:
            甲乙方信息列表
        """
        parties = []

        party_label = r'(?:甲方|乙方|委托方|受托方|出租方|出租人|承租方|承租人|租受人|发包方|承包方)(?:[（(][^）)]*[）)])?'
        party_patterns = [
            (rf'({party_label})[：:]\s*(.+?)(?=\s*{party_label}[：:]|[\n\r，,。.]|$)', None),
        ]

        # 只在前2000字符中查找（甲乙方通常在合同开头）
        search_text = text[:2000] if len(text) > 2000 else text

        for pattern, party_type in party_patterns:
            matches = re.finditer(pattern, search_text)
            for match in matches:
                matched_party_type = party_type or match.group(1).strip()
                company_name = match.group(2).strip() if party_type is None else match.group(1).strip()
                company_name = self._clean_company_name(company_name)

                if company_name and len(company_name) > 2 and self._looks_like_company_name(company_name):
                    parties.append({
                        "type": matched_party_type,
                        "name": company_name,
                        "location": "合同开头"
                    })

        # 去重
        seen = set()
        unique_parties = []
        for party in parties:
            key = f"{party['type']}_{party['name']}"
            if key not in seen:
                seen.add(key)
                unique_parties.append(party)

        return unique_parties

    def validate_companies(self, parties: List[Dict[str, Any]], skip_liandong: bool = True, mock_mode: bool = False) -> List[Dict[str, Any]]:
        """
        验证公司列表

        Args:
            parties: 甲乙方信息列表
            skip_liandong: 是否跳过联东相关公司的验证

        Returns:
            验证结果列表
        """
        results = []

        for party in parties:
            party_type = party.get("type", "")
            company_name = party.get("name", "")

            # 检查是否是联东公司
            is_liandong = self._is_liandong_company(company_name)

            if is_liandong and skip_liandong:
                results.append({
                    "party_type": party_type,
                    "contract_name": company_name,
                    "skip": True,
                    "skip_reason": "联东关联公司，跳过验证",
                    "location": party.get("location", "")
                })
                continue

            # 调用天眼查API验证
            if mock_mode:
                # Mock模式：模拟验证结果（用于测试）
                verification = {
                    "valid": True,
                    "official_name": company_name,
                    "match_type": "exact",
                    "confidence": "high",
                    "reason": "模拟验证通过（Mock模式）",
                    "info": {}
                }
            else:
                verification = self.client.verify_company_name(company_name)

            result = {
                "party_type": party_type,
                "contract_name": company_name,
                "location": party.get("location", ""),
                "skip": False
            }

            # 合并验证结果
            if verification.get("valid"):
                result.update({
                    "status": "pass",
                    "official_name": verification.get("official_name"),
                    "match_type": verification.get("match_type"),
                    "confidence": verification.get("confidence"),
                    "reason": verification.get("reason"),
                    "company_info": verification.get("info", {})
                })
            elif verification.get("match_type") == "api_error":
                # API错误时，标记为警告而不是失败
                result.update({
                    "status": "warning",
                    "official_name": "",
                    "match_type": "api_error",
                    "confidence": "low",
                    "reason": "天眼查API调用失败，请检查配置",
                    "suggestion": "请登录 https://open.tianyancha.com/ 获取正确的授权Token"
                })
            else:
                result.update({
                    "status": "fail",
                    "official_name": verification.get("official_name", ""),
                    "match_type": verification.get("match_type"),
                    "confidence": verification.get("confidence", "low"),
                    "reason": verification.get("reason", "验证失败"),
                    "suggestion": self._get_suggestion(verification)
                })

            if not mock_mode:
                self._attach_dishonest_check(result, verification, company_name)

            results.append(result)

        return results

    def _attach_dishonest_check(self, result: Dict[str, Any], verification: Dict[str, Any], company_name: str) -> None:
        """追加失信人查询结果；接口异常只作为警示，不阻断原有工商核验。"""
        keyword = (
            verification.get("official_name")
            or (verification.get("info") or {}).get("name")
            or company_name
        )
        dishonest_result = self.client.search_dishonest_person(keyword, page_size=5, page_num=1)
        check = self._format_dishonest_check(dishonest_result)
        result["dishonest_check"] = check

        if check["status"] == "hit":
            result["status"] = "fail"
            result["risk_type"] = "dishonest_executor"
            result["reason"] = f"该主体被列为失信被执行人，天眼查命中 {check['total']} 条记录"
            result["suggestion"] = "建议谨慎签约，必要时要求对方提供担保、保证金、预付款或其他增信措施；风险未排除前不建议继续签署。"
        elif check["status"] == "warning" and result.get("status") == "pass":
            result["status"] = "warning"
            result["reason"] = check["reason"]
            result["suggestion"] = "失信被执行人信息未能自动核验，请人工登录天眼查或中国执行信息公开网复核。"

    def _format_dishonest_check(self, api_result: Dict[str, Any]) -> Dict[str, Any]:
        error_code = api_result.get("error_code", -1)
        reason = api_result.get("reason") or "未知错误"
        result = api_result.get("result") or {}
        items = result.get("items") or []
        total = result.get("total") or 0

        if error_code == 0:
            return {
                "status": "hit" if total > 0 else "pass",
                "error_code": error_code,
                "reason": "命中失信被执行人记录" if total > 0 else "未查询到失信被执行人记录",
                "total": total,
                "items": [self._extract_dishonest_item(item) for item in items[:5]],
            }

        if error_code == 300000:
            return {
                "status": "pass",
                "error_code": error_code,
                "reason": "未查询到失信被执行人记录",
                "total": 0,
                "items": [],
            }

        return {
            "status": "warning",
            "error_code": error_code,
            "reason": self.DISHONEST_WARNING_CODES.get(error_code, reason),
            "total": 0,
            "items": [],
        }

    def _extract_dishonest_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "iname": item.get("iname"),
            "casecode": item.get("casecode"),
            "courtname": item.get("courtname"),
            "performance": item.get("performance"),
            "disrupttypename": item.get("disrupttypename"),
            "amountInvolved": item.get("amountInvolved"),
            "publishdate": item.get("publishdate"),
        }

    def validate_contract(self, file_content: bytes, filename: str, skip_liandong: bool = True, mock_mode: bool = None) -> Dict[str, Any]:
        """
        验证合同中的所有公司名称

        Args:
            file_content: 文件内容
            filename: 文件名
            skip_liandong: 是否跳过联东公司验证

        Returns:
            验证报告 {
                "summary": {"total": n, "passed": n, "failed": n, "skipped": n},
                "results": [...],
                "issues": [...]
            }
        """
        print(f"[公司验证] 开始验证合同: {filename}")

        ext = filename.split(".")[-1].lower()

        # 提取甲乙方信息
        if ext == "docx":
            doc = Document(BytesIO(file_content))
            parties = self.extract_party_info(doc)
        else:
            # 对于非docx文件，尝试从提取的文本中获取
            text = str(file_content, "utf-8", errors="ignore")
            parties = self.extract_party_info_from_text(text)

        if not parties:
            return {
                "summary": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
                "results": [],
                "issues": [],
                "warning": "未能从合同中提取到甲乙方信息"
            }

        # 验证每个公司
        # 首先检查API是否可用
        if mock_mode is None:
            # 自动检测：先尝试一个简单的API调用
            test_result = self.client.search_company("测试")
            mock_mode = (test_result.get("error_code", -1) != 0)
            if mock_mode:
                print("[公司验证] API不可用，使用Mock模式")

        results = self.validate_companies(parties, skip_liandong, mock_mode=mock_mode)

        # 汇总结果
        passed = sum(1 for r in results if r.get("status") == "pass")
        failed = sum(1 for r in results if r.get("status") == "fail")
        warning = sum(1 for r in results if r.get("status") == "warning")
        skipped = sum(1 for r in results if r.get("skip", False))
        dishonest = sum(1 for r in results if (r.get("dishonest_check") or {}).get("status") == "hit")

        # 提取问题
        issues = []
        for r in results:
            if r.get("status") == "fail":
                dishonest_hit = (r.get("dishonest_check") or {}).get("status") == "hit"
                issues.append({
                    "level": "high" if dishonest_hit or r.get("match_type") == "not_found" else "medium",
                    "risk_type": r.get("risk_type", "company_validation"),
                    "party_type": r.get("party_type"),
                    "contract_name": r.get("contract_name"),
                    "official_name": r.get("official_name", ""),
                    "reason": r.get("reason"),
                    "suggestion": r.get("suggestion", ""),
                    "dishonest_check": r.get("dishonest_check")
                })

        summary = {
            "total": len(results),
            "passed": passed,
            "failed": failed,
            "warning": warning,
            "dishonest": dishonest,
            "skipped": skipped
        }

        print(f"[公司验证] 验证完成: 通过{passed}, 失败{failed}, 警示{warning}, 失信{dishonest}, 跳过{skipped}")

        return {
            "summary": summary,
            "results": results,
            "issues": issues
        }

    def _clean_company_name(self, name: str) -> str:
        """清理公司名称"""
        if not name:
            return ""
        # 去除多余空格
        name = name.strip()
        # 去除括号内的说明文字
        name = re.sub(r'[\(（].*?[\)）]', '', name)
        # 去除常见的非名称内容
        name = re.sub(r'^.*(名称|单位)[\s:：]*', '', name)
        return name.strip()

    def _extract_name_from_cell(self, text: str) -> Optional[str]:
        """从单元格中提取公司名称"""
        # 尝试匹配 "甲方：XXX公司" 或 "XXX公司" 的模式
        patterns = [
            r'(?:甲方|乙方|委托方|受托方|出租方|出租人|承租方|承租人|租受人|发包方|承包方)(?:[（(][^）)]*[）)])?[：:]\s*([^\n]+)',
            r'([一-龥]{2,}(?:公司|企业|集团|厂|店)[^\n]*)',
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                name = match.group(1).strip()
                if len(name) > 3:
                    return self._clean_company_name(name)

        return None

    def _looks_like_company_name(self, text: str) -> bool:
        """
        判断文本是否像公司名称
        """
        if not text or len(text) < 4:
            return False

        text = text.strip()
        if text in {"甲方", "乙方", "丙方", "出租人", "承租人", "租受人", "委托方", "受托方", "发包方", "承包方"}:
            return False

        if len(text) > 80:
            return False

        # 排除占位符
        placeholders = ['请填写', '填写内容', '已填写', '【', '详见', '详见附件', '详见合同', '具体',
                       '为准', '如下', '如下：', '包括', '等', '、']
        if any(p in text for p in placeholders):
            return False

        # 排除纯数字
        if text.strip().isdigit():
            return False

        # 排除含金额或"/"选项的文本
        if re.search(r'\d+元|/\s', text):
            return False

        # 排除描述性语句（即使包含"公司"等后缀，有这些词也不是公司名）
        desc_words = ['任职', '不少于', '不超过', '情绪', '沟通', '具有', '具备',
                      '应当', '需要', '要求', '按照', '根据', '符合', '负责',
                      '年以上', '岁以下', '身体健康', '无犯罪',
                      '扣除', '有权', '解除', '违约', '合同约定', '经甲方', '未经甲方',
                      '费用', '违约金', '服务费', '赔偿',
                      '发生', '出现', '执勤', '饮酒', '打架', '殴打', '争执', '借钱',
                      '索要', '盗窃', '自盗', '经查证', '属实', '缺岗', '不良影响']
        if any(w in text for w in desc_words):
            return False

        # 公司后缀 — 出现即可确认为公司名称
        company_suffixes = ['公司', '企业', '集团', '有限公司', '股份', '事务所', '合作社', '研究院']
        if any(s in text for s in company_suffixes):
            return True

        # 行业词太泛（"服务费"、"保安执勤"都有），仅在文本很短时辅助判断
        industry_words = ['科技', '物业', '保安', '投资', '管理', '咨询', '贸易', '实业', '厂', '店']
        if any(w in text for w in industry_words) and len(text) <= 8:
            return True

        return False

    def _is_liandong_company(self, name: str) -> bool:
        """判断是否是联东关联公司"""
        if not name:
            return False
        for keyword in self.LIANDONG_COMPANIES:
            if keyword in name:
                return True
        return False

    def _get_suggestion(self, verification: Dict[str, Any]) -> str:
        """根据验证结果生成建议"""
        match_type = verification.get("match_type", "")

        if match_type == "not_found":
            return "该公司在工商系统中未找到，请确认公司名称是否正确，或联系对方确认准确的工商注册名称"
        elif match_type == "different":
            official = verification.get("official_name", "")
            return f"工商系统中名称为「{official}」，请核对合同中的公司名称是否准确"
        elif match_type == "fuzzy":
            return "公司名称与工商信息相似但可能存在差异，建议确认准确的工商注册名称"
        else:
            return "请确认公司名称填写是否正确"


# 全局实例（使用环境变量中的token）
def get_company_validator():
    """获取公司验证器实例"""
    import os
    token = os.getenv("TIANYANCHA_API_TOKEN")
    return CompanyValidator(api_token=token)


# 测试代码
if __name__ == "__main__":
    # 测试用例
    validator = CompanyValidator(api_token="lO691h689")

    # 测试纯文本提取
    test_text = """
    甲方：北京百度网讯科技有限公司
    乙方：北京字节跳动科技有限公司

    本合同由以下双方签订：
    委托方：腾讯科技（深圳）有限公司
    受托方：阿里巴巴网络技术有限公司
    """

    parties = validator.extract_party_info_from_text(test_text)
    print("提取的甲乙方:")
    for p in parties:
        print(f"  {p['type']}: {p['name']}")

    # 测试验证
    if parties:
        results = validator.validate_companies(parties)
        print("\n验证结果:")
        for r in results:
            print(f"  {r}")
