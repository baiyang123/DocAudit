# test_company_validation.py
"""
公司名称验证功能测试
"""
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from company_validator import CompanyValidator
from tianyancha_client import TianyanchaClient


def test_tianyancha_client():
    """测试天眼查客户端"""
    print("\n=== 测试天眼查客户端 ===")

    # 使用用户提供的测试token
    client = TianyanchaClient(api_token="lO691h689")

    # 测试搜索
    print("\n1. 测试企业搜索:")
    result = client.search_company("百度")
    print(f"   搜索结果码: {result.get('error_code')}")
    if result.get('error_code') == 0:
        items = result.get('result', {}).get('items', [])
        if items:
            print(f"   找到: {items[0].get('name')}")
    else:
        print(f"   错误: {result.get('reason')}")

    # 测试名称验证
    print("\n2. 测试名称验证:")
    verification = client.verify_company_name("北京百度网讯科技有限公司")
    print(f"   验证结果: {verification.get('valid')}")
    print(f"   匹配类型: {verification.get('match_type')}")
    print(f"   原因: {verification.get('reason')}")


def test_company_validator():
    """测试公司验证器"""
    print("\n=== 测试公司验证器 ===")

    validator = CompanyValidator(api_token="lO691h689")

    # 测试从文本提取甲乙方
    print("\n1. 测试甲乙方提取:")
    test_text = """
    甲方：北京百度网讯科技有限公司
    乙方：北京字节跳动科技有限公司

    本合同由以下双方签订：
    委托方：腾讯科技（深圳）有限公司
    受托方：阿里巴巴网络技术有限公司
    """

    parties = validator.extract_party_info_from_text(test_text)
    print(f"   提取到 {len(parties)} 个合同主体:")
    for p in parties:
        print(f"     - {p['type']}: {p['name']}")

    # 测试验证
    if parties:
        print("\n2. 测试公司验证:")
        results = validator.validate_companies(parties[:2])  # 只验证前两个
        for r in results:
            status = r.get('status', 'unknown')
            print(f"   {r['party_type']} - {r['contract_name']}: {status}")
            if status == 'fail':
                print(f"     原因: {r.get('reason')}")
                print(f"     建议: {r.get('suggestion')}")


def test_with_docx():
    """测试处理真实docx文件"""
    print("\n=== 测试处理真实合同文件 ===")

    from docx import Document
    from io import BytesIO

    # 创建一个简单的测试文档
    doc = Document()
    doc.add_paragraph("物业服务合同")
    doc.add_paragraph("")
    doc.add_paragraph("甲方：联东物业管理有限公司")
    doc.add_paragraph("乙方：北京百度网讯科技有限公司")
    doc.add_paragraph("")
    doc.add_paragraph("本合同由双方自愿签订...")

    # 保存到内存
    from io import BytesIO
    buffer = BytesIO()
    doc.save(buffer)
    content = buffer.getvalue()

    # 验证
    validator = CompanyValidator(api_token="lO691h689")
    result = validator.validate_contract(content, "test_contract.docx")

    print(f"\n验证摘要:")
    summary = result.get('summary', {})
    print(f"   总计: {summary.get('total')}")
    print(f"   通过: {summary.get('passed')}")
    print(f"   失败: {summary.get('failed')}")
    print(f"   跳过: {summary.get('skipped')}")

    if result.get('issues'):
        print(f"\n发现的问题:")
        for issue in result['issues']:
            print(f"   - {issue.get('party_type')}: {issue.get('reason')}")


if __name__ == "__main__":
    print("公司名称验证功能测试")
    print("=" * 50)

    # 运行测试
    test_tianyancha_client()
    test_company_validator()
    test_with_docx()

    print("\n测试完成!")
