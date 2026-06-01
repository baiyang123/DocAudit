# header_comparator.py
"""
抬头对比模块 - 用于对比补充协议与主合同的抬头字段
对比字段：客户名称、购买房产编号、面积、价格、主合同编号等
"""
import re
from io import BytesIO
from docx import Document
from typing import Dict, List, Optional, Tuple


class HeaderComparator:
    """抬头对比器"""

    # 字段提取的正则模式
    PATTERNS = {
        'customer_name': [
            r'买方[：:]\s*([^\n]+)',
            r'甲方[：:]\s*([^\n]+)',
            r'客户名称[：:]\s*([^\n]+)',
            r'购房人[：:]\s*([^\n]+)',
            r'买受人[：:]\s*([^\n]+)',
        ],
        'property_number': [
            r'房产编号[：:]\s*([^\n]+)',
            r'物业编号[：:]\s*([^\n]+)',
            r'房号[：:]\s*([^\n]+)',
            r'房屋编号[：:]\s*([^\n]+)',
            r'购买房产[：:]\s*([^\n]+)',
            r'标的物[：:]\s*([^\n]+)',
        ],
        'area': [
            r'面积[：:]\s*(\d+(?:\.\d+)?)\s*([平万]方米|m²)',
            r'建筑面积[：:]\s*(\d+(?:\.\d+)?)\s*([平万]方米|m²)',
            r'套内面积[：:]\s*(\d+(?:\.\d+)?)\s*([平万]方米|m²)',
            r'房屋面积[：:]\s*(\d+(?:\.\d+)?)\s*([平万]方米|m²)',
        ],
        'price': [
            r'总价[：:]\s*([¥￥]?\s*(?:\d+,)*\d+(?:\.\d+)?)\s*(?:元|万元)?',
            r'合同价款[：:]\s*([¥￥]?\s*(?:\d+,)*\d+(?:\.\d+)?)\s*(?:元|万元)?',
            r'购房款[：:]\s*([¥￥]?\s*(?:\d+,)*\d+(?:\.\d+)?)\s*(?:元|万元)?',
            r'交易价格[：:]\s*([¥￥]?\s*(?:\d+,)*\d+(?:\.\d+)?)\s*(?:元|万元)?',
        ],
        'main_contract_number': [
            r'主合同编号[：:]\s*([A-Za-z0-9\-]+)',
            r'原合同编号[：:]\s*([A-Za-z0-9\-]+)',
            r'原合同号[：:]\s*([A-Za-z0-9\-]+)',
            r'合同编号[：:]\s*([A-Za-z0-9\-]+)',
            r'合同号[：:]\s*([A-Za-z0-9\-]+)',
        ]
    }

    # 字段显示名称
    FIELD_NAMES = {
        'customer_name': '客户名称',
        'property_number': '房产编号',
        'area': '面积',
        'price': '价格',
        'main_contract_number': '主合同编号'
    }

    def __init__(self):
        """初始化对比器"""
        pass

    def extract_from_docx(self, file_content: bytes, filename: str) -> Dict[str, str]:
        """
        从 DOCX 文件中提取抬头字段

        Args:
            file_content: 文件内容（bytes）
            filename: 文件名

        Returns:
            字段值字典，如 {'customer_name': 'xxx', 'property_number': 'xxx', ...}
        """
        try:
            doc = Document(BytesIO(file_content))

            # 提取所有文本
            all_text = "\n".join([para.text for para in doc.paragraphs])

            # 提取表格中的文本
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        all_text += "\n" + cell.text

            # 从文本中提取字段
            return self._extract_fields_from_text(all_text)

        except Exception as e:
            print(f"[抬头对比] 解析DOCX失败: {e}")
            return {}

    def extract_from_text(self, text: str) -> Dict[str, str]:
        """
        从文本中提取抬头字段

        Args:
            text: 合同文本

        Returns:
            字段值字典
        """
        return self._extract_fields_from_text(text)

    def _extract_fields_from_text(self, text: str) -> Dict[str, str]:
        """从文本中提取字段值"""
        result = {}

        for field_key, patterns in self.PATTERNS.items():
            value = None
            for pattern in patterns:
                match = re.search(pattern, text)
                if match:
                    value = match.group(1).strip()
                    # 清理提取的值
                    value = self._clean_value(value, field_key)
                    if value:
                        break

            if value:
                result[field_key] = value

        return result

    def _clean_value(self, value: str, field_key: str) -> str:
        """清理字段值"""
        if not value:
            return ""

        # 去除多余的空白
        value = re.sub(r'\s+', ' ', value).strip()

        # 针对不同字段的特殊处理
        if field_key == 'customer_name':
            # 去除常见的称呼前缀
            value = re.sub(r'^(买方|甲方|客户|购房人|买受人)[：:]\s*', '', value)
            # 限制长度
            if len(value) > 50:
                value = value[:50]

        elif field_key == 'property_number':
            # 标准化房产编号格式
            value = re.sub(r'[^\w\-#号栋层室]', '', value)

        elif field_key == 'area':
            # 提取数字部分
            match = re.search(r'(\d+(?:\.\d+)?)', value)
            if match:
                value = match.group(1) + '㎡'

        elif field_key == 'price':
            # 标准化价格格式
            value = re.sub(r'[,\s]', '', value)
            # 如果是纯数字，添加单位
            if re.match(r'^\d+(?:\.\d+)?$', value):
                value = value + '元'

        elif field_key == 'main_contract_number':
            # 标准化合同编号
            value = re.sub(r'[\s\-]', '', value)

        return value

    def compare(self, supplement_content: bytes, supplement_filename: str,
                main_content: Optional[bytes] = None, main_filename: Optional[str] = None) -> Dict:
        """
        对比补充协议与主合同的抬头字段

        Args:
            supplement_content: 补充协议内容
            supplement_filename: 补充协议文件名
            main_content: 主合同内容（可选）
            main_filename: 主合同文件名（可选）

        Returns:
            对比结果字典
        """
        print(f"[抬头对比] 开始对比: {supplement_filename}")

        # 提取补充协议字段
        supplement_fields = self.extract_from_docx(supplement_content, supplement_filename)
        print(f"[抬头对比] 补充协议提取字段: {list(supplement_fields.keys())}")

        # 如果没有主合同，返回跳过状态
        if not main_content:
            return {
                'skipped': True,
                'message': '未上传主合同',
                'items': []
            }

        # 提取主合同字段
        main_fields = self.extract_from_docx(main_content, main_filename)
        print(f"[抬头对比] 主合同提取字段: {list(main_fields.keys())}")

        # 对比字段
        comparison_items = []

        for field_key in self.PATTERNS.keys():
            field_name = self.FIELD_NAMES[field_key]
            supplement_value = supplement_fields.get(field_key, '')
            main_value = main_fields.get(field_key, '')

            # 判断是否匹配
            matched = self._is_field_matched(field_key, supplement_value, main_value)

            # 生成建议
            suggestion = None
            if not matched and main_value:
                suggestion = f'主合同中该字段为"{main_value}"，请确认补充协议是否填写正确'

            comparison_items.append({
                'field_key': field_key,
                'field_name': field_name,
                'supplement_value': supplement_value,
                'main_value': main_value,
                'matched': matched,
                'suggestion': suggestion
            })

        # 统计结果
        matched_count = sum(1 for item in comparison_items if item['matched'])
        total_count = len(comparison_items)

        result = {
            'skipped': False,
            'supplement_filename': supplement_filename,
            'main_filename': main_filename or 'unknown',
            'items': comparison_items,
            'summary': {
                'total': total_count,
                'matched': matched_count,
                'mismatched': total_count - matched_count
            }
        }

        print(f"[抬头对比] 完成: 匹配{matched_count}/{total_count}")
        return result

    def _is_field_matched(self, field_key: str, supplement_value: str, main_value: str) -> bool:
        """
        判断字段是否匹配

        Args:
            field_key: 字段键
            supplement_value: 补充协议值
            main_value: 主合同值

        Returns:
            是否匹配
        """
        # 如果任一值为空，认为不匹配
        if not supplement_value or not main_value:
            return False

        # 针对不同字段的匹配逻辑
        if field_key == 'customer_name':
            # 客户名称：去除空格、标点后比较
            s_clean = re.sub(r'[\s,。，、]', '', supplement_value)
            m_clean = re.sub(r'[\s,。，、]', '', main_value)
            return s_clean == m_clean or s_clean in m_clean or m_clean in s_clean

        elif field_key == 'property_number':
            # 房产编号：标准化后比较
            s_clean = re.sub(r'[^\w]', '', supplement_value)
            m_clean = re.sub(r'[^\w]', '', main_value)
            return s_clean == m_clean

        elif field_key == 'area':
            # 面积：提取数字后比较（允许小误差）
            s_match = re.search(r'(\d+(?:\.\d+)?)', supplement_value)
            m_match = re.search(r'(\d+(?:\.\d+)?)', main_value)
            if s_match and m_match:
                s_area = float(s_match.group(1))
                m_area = float(m_match.group(1))
                # 允许1%的误差
                return abs(s_area - m_area) / max(m_area, 1) < 0.01
            return False

        elif field_key == 'price':
            # 价格：提取数字后比较
            s_match = re.search(r'(\d+(?:\.\d+)?)', supplement_value)
            m_match = re.search(r'(\d+(?:\.\d+)?)', main_value)
            if s_match and m_match:
                s_price = float(s_match.group(1))
                m_price = float(m_match.group(1))
                # 允许1%的误差
                return abs(s_price - m_price) / max(m_price, 1) < 0.01
            return False

        elif field_key == 'main_contract_number':
            # 主合同编号：标准化后比较
            s_clean = re.sub(r'[\s\-]', '', supplement_value)
            m_clean = re.sub(r'[\s\-]', '', main_value)
            return s_clean == m_clean

        # 默认：精确匹配
        return supplement_value == main_value


# 创建全局实例
header_comparator = HeaderComparator()


def compare_headers(supplement_content: bytes, supplement_filename: str,
                    main_content: Optional[bytes] = None, main_filename: Optional[str] = None) -> Dict:
    """
    对比补充协议与主合同的抬头字段（便捷函数）

    Args:
        supplement_content: 补充协议内容
        supplement_filename: 补充协议文件名
        main_content: 主合同内容（可选）
        main_filename: 主合同文件名（可选）

    Returns:
        对比结果字典
    """
    return header_comparator.compare(
        supplement_content, supplement_filename,
        main_content, main_filename
    )
