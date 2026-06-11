# tianyancha_client.py
"""
天眼查API客户端 - 用于查询企业工商信息
"""
import requests
import re
from typing import Dict, Any, Optional, List
from urllib.parse import quote


class TianyanchaClient:
    """天眼查API客户端"""

    # 接口配置
    API_816_URL = "http://open.api.tianyancha.com/services/open/search/2.0"  # 接口816 - 更便宜(0.01元/次)
    API_776_URL = "http://open.api.tianyancha.com/services/v4/open/searchV3"  # 接口776 - 备用(0.20元/次)
    API_843_DISHONEST_URL = "http://open.api.tianyancha.com/services/open/jr/dishonest/2.0"

    def __init__(self, api_token: str = None):
        """
        初始化客户端

        Args:
            api_token: 天眼查开放平台的授权token
        """
        self.api_token = api_token
        self.session = requests.Session()

    def _get_headers(self) -> Dict[str, str]:
        """获取请求头"""
        return {
            "Authorization": self.api_token
        }

    def search_company(self, keyword: str) -> Dict[str, Any]:
        """
        搜索企业（优先使用接口816，失败时回退到接口776）
        通过关键词搜索企业列表

        Args:
            keyword: 搜索关键词（公司名称）

        Returns:
            搜索结果 {"error_code": 0, "result": {"total": n, "items": [...]}}
        """
        if not self.api_token:
            return {"error_code": -1, "reason": "未配置天眼查API Token"}

        params = {"word": keyword}

        # 优先使用接口816（更便宜）
        urls = [
            (self.API_816_URL, "接口816"),
            (self.API_776_URL, "接口776")
        ]

        for url, name in urls:
            try:
                print(f"[天眼查] 使用{name}搜索企业: {keyword}")
                response = self.session.get(
                    url,
                    params=params,
                    headers=self._get_headers(),
                    timeout=10
                )

                result = response.json()
                error_code = result.get("error_code", -1)

                if error_code == 0:
                    # 兼容两种接口的返回格式
                    if "result" in result and isinstance(result["result"], dict):
                        total = result["result"].get("total", 0)
                        items = result["result"].get("items", [])
                    elif "result" in result and isinstance(result["result"], list):
                        # 接口816直接返回数组
                        items = result["result"]
                        total = len(items)
                    else:
                        items = []
                        total = 0

                    print(f"[天眼查] {name}搜索成功，找到 {total} 条结果，返回前 {len(items)} 条")
                    return result
                else:
                    reason = result.get("reason", "未知错误")
                    print(f"[天眼查] {name}搜索失败: {reason}，尝试备用接口...")
                    # 继续尝试下一个接口
                    continue

            except requests.exceptions.Timeout:
                print(f"[天眼查] {name}请求超时，尝试备用接口...")
                continue
            except Exception as e:
                print(f"[天眼查] {name}请求异常: {str(e)}，尝试备用接口...")
                continue

        # 所有接口都失败
        return {"error_code": -3, "reason": "所有搜索接口均不可用"}

    def search_dishonest_person(self, keyword: str, page_size: int = 5, page_num: int = 1) -> Dict[str, Any]:
        """
        查询失信人信息（接口ID: 843）。

        Args:
            keyword: 公司名称、公司ID、注册号或统一社会信用代码
            page_size: 每页条数，天眼查最大50条
            page_num: 当前页数
        """
        if not self.api_token:
            return {"error_code": -1, "reason": "未配置天眼查API Token"}
        if not keyword or not keyword.strip():
            return {"error_code": -1, "reason": "失信人查询关键字为空"}

        params = {
            "keyword": keyword.strip(),
            "pageSize": max(1, min(int(page_size or 5), 50)),
            "pageNum": max(1, int(page_num or 1)),
        }

        try:
            print(f"[天眼查] 查询失信人: {keyword}")
            response = self.session.get(
                self.API_843_DISHONEST_URL,
                params=params,
                headers=self._get_headers(),
                timeout=10
            )
            result = response.json()
            error_code = result.get("error_code", -1)

            if error_code == 0:
                total = (result.get("result") or {}).get("total", 0)
                items = (result.get("result") or {}).get("items", []) or []
                print(f"[天眼查] 失信人查询成功，命中 {total} 条，返回 {len(items)} 条")
            elif error_code == 300000:
                print(f"[天眼查] 失信人查询无结果: {keyword}")
            else:
                print(f"[天眼查] 失信人查询失败: {result.get('reason', '未知错误')}")

            return result

        except requests.exceptions.Timeout:
            return {"error_code": -2, "reason": "失信人查询请求超时"}
        except Exception as e:
            return {"error_code": -3, "reason": f"失信人查询请求异常: {str(e)}"}

    def get_company_baseinfo(self, name: str = None, company_id: int = None) -> Dict[str, Any]:
        """
        获取企业基本信息（接口ID: 1116）
        通过公司名称或ID获取企业详细信息

        Args:
            name: 公司名称
            company_id: 公司ID（天眼查内部ID）

        Returns:
            企业基本信息 {"error_code": 0, "result": {...}}
        """
        if not self.api_token:
            return {"error_code": -1, "reason": "未配置天眼查API Token"}

        url = f"{self.base_url}/baseinfo"

        # 优先使用ID查询
        if company_id:
            params = {"id": company_id}
        elif name:
            params = {"name": name}
        else:
            return {"error_code": -1, "reason": "必须提供name或company_id参数"}

        try:
            print(f"[天眼查] 获取企业信息: {name or company_id}")
            response = self.session.get(
                url,
                params=params,
                headers=self._get_headers(),
                timeout=10
            )

            result = response.json()
            error_code = result.get("error_code", -1)

            if error_code == 0:
                company_info = result.get("result", {})
                company_name = company_info.get("name", "")
                print(f"[天眼查] 获取成功: {company_name}")
            else:
                reason = result.get("reason", "未知错误")
                print(f"[天眼查] 获取失败: {reason}")

            return result

        except requests.exceptions.Timeout:
            return {"error_code": -2, "reason": "请求超时"}
        except Exception as e:
            return {"error_code": -3, "reason": f"请求异常: {str(e)}"}

    def verify_company_name(self, contract_name: str, fuzzy_match: bool = True) -> Dict[str, Any]:
        """
        验证公司名称是否在工商信息中存在

        Args:
            contract_name: 合同中的公司名称
            fuzzy_match: 是否启用模糊匹配（处理常见简称差异）

        Returns:
            验证结果 {
                "valid": True/False,
                "contract_name": "合同中的名称",
                "official_name": "工商注册名称",
                "match_type": "exact/partial/fuzzy/not_found",
                "confidence": "high/medium/low",
                "info": {...企业基本信息...}
            }
        """
        if not contract_name or not contract_name.strip():
            return {
                "valid": False,
                "contract_name": contract_name,
                "match_type": "empty",
                "reason": "公司名称为空"
            }

        # 预处理名称
        clean_name = self._clean_company_name(contract_name)

        # 先精确搜索
        search_result = self.search_company(clean_name)

        if search_result.get("error_code") != 0:
            return {
                "valid": False,
                "contract_name": contract_name,
                "match_type": "api_error",
                "reason": search_result.get("reason", "API调用失败")
            }

        items = search_result.get("result", {}).get("items", [])
        total = search_result.get("result", {}).get("total", 0)

        if total == 0:
            # 尝试去掉公司类型后缀再搜索
            simplified_name = self._simplify_company_name(clean_name)
            if simplified_name != clean_name:
                search_result = self.search_company(simplified_name)
                items = search_result.get("result", {}).get("items", [])
                total = search_result.get("result", {}).get("total", 0)

        if total == 0:
            return {
                "valid": False,
                "contract_name": contract_name,
                "match_type": "not_found",
                "reason": "未在工商系统中找到该公司"
            }

        # 检查是否有精确匹配
        exact_match = None
        partial_matches = []

        for item in items:
            official_name = item.get("name", "")
            if self._is_exact_match(clean_name, official_name):
                exact_match = item
                break
            elif fuzzy_match and self._is_fuzzy_match(clean_name, official_name):
                partial_matches.append(item)

        # 优先返回精确匹配
        if exact_match:
            return {
                "valid": True,
                "contract_name": contract_name,
                "official_name": exact_match.get("name"),
                "match_type": "exact",
                "confidence": "high",
                "reason": "公司名称与工商信息完全一致",
                "info": self._extract_company_info(exact_match)
            }

        # 如果有部分匹配，返回最相似的一个
        if partial_matches and fuzzy_match:
            best_match = partial_matches[0]
            similarity = self._calculate_similarity(clean_name, best_match.get("name", ""))

            return {
                "valid": similarity >= 0.7,  # 相似度阈值
                "contract_name": contract_name,
                "official_name": best_match.get("name"),
                "match_type": "fuzzy",
                "confidence": "medium" if similarity >= 0.8 else "low",
                "similarity": similarity,
                "reason": f"公司名称相似度{similarity:.1%}，" +
                          ("可能存在名称差异" if similarity < 0.8 else "名称基本一致"),
                "info": self._extract_company_info(best_match)
            }

        # 返回第一个搜索结果（即使不完全匹配）
        first_result = items[0]
        return {
            "valid": False,
            "contract_name": contract_name,
            "official_name": first_result.get("name"),
            "match_type": "different",
            "confidence": "low",
            "reason": f"找到相似公司但名称不一致: {first_result.get('name')}",
            "info": self._extract_company_info(first_result)
        }

    def _clean_company_name(self, name: str) -> str:
        """清理公司名称"""
        if not name:
            return ""
        # 去除多余空格和特殊字符
        name = name.strip()
        # 去除常见的非公司名称字符
        name = re.sub(r'[\(（].*?[\)）]', '', name)  # 去除括号内容
        return name

    def _simplify_company_name(self, name: str) -> str:
        """简化公司名称（去除公司类型后缀）用于模糊搜索"""
        if not name:
            return ""
        # 去除公司类型后缀
        suffixes = [
            r'有限公司$', r'股份有限公司$', r'有限责任公司$',
            r'集团有限公司$', r'科技有限公司$', r'投资有限公司$',
            r'发展有限公司$', r'实业有限公司$', r'贸易有限公司$',
            r'公司$', r'集团$', r'厂$', r'店$'
        ]
        simplified = name
        for suffix in suffixes:
            simplified = re.sub(suffix, '', simplified)
        return simplified.strip()

    def _is_exact_match(self, name1: str, name2: str) -> bool:
        """判断是否完全匹配"""
        clean1 = self._clean_company_name(name1)
        clean2 = self._clean_company_name(name2)
        return clean1 == clean2 or clean1.replace(" ", "") == clean2.replace(" ", "")

    def _is_fuzzy_match(self, name1: str, name2: str) -> bool:
        """判断是否模糊匹配"""
        similarity = self._calculate_similarity(name1, name2)
        return similarity >= 0.6

    def _calculate_similarity(self, name1: str, name2: str) -> float:
        """计算两个名称的相似度（简单算法）"""
        clean1 = self._clean_company_name(name1)
        clean2 = self._clean_company_name(name2)

        # 简单的包含关系判断
        if clean1 in clean2 or clean2 in clean1:
            return 0.8

        # 使用编辑距离
        len1, len2 = len(clean1), len(clean2)
        if len1 == 0 or len2 == 0:
            return 0.0

        # 简化的相似度计算
        max_len = max(len1, len2)
        common = 0
        for c in clean1:
            if c in clean2:
                common += 1

        return common / max_len

    def _extract_company_info(self, item: Dict) -> Dict[str, Any]:
        """提取企业关键信息"""
        return {
            "name": item.get("name"),
            "id": item.get("id"),
            "reg_status": item.get("regStatus"),
            "credit_code": item.get("creditCode"),
            "legal_person": item.get("legalPersonName"),
            "reg_capital": item.get("regCapital"),
            "estiblish_time": item.get("estiblishTime"),
            "base": item.get("base")
        }


# 测试代码
if __name__ == "__main__":
    # 测试账号（用户提供）
    TEST_TOKEN = "lO691h689"

    client = TianyanchaClient(api_token=TEST_TOKEN)

    # 测试搜索
    print("\n=== 测试企业搜索 ===")
    result = client.search_company("百度")
    print(f"搜索结果: {result}")

    # 测试名称验证
    print("\n=== 测试名称验证 ===")
    verification = client.verify_company_name("北京百度网讯科技有限公司")
    print(f"验证结果: {verification}")
