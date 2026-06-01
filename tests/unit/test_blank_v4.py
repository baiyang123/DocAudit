# test_blank_v4.py
"""
测试 V4 空白项检测器
"""
import sys
from blank_detector_v4 import blank_detector_v4


def test_with_text():
    """测试纯文本空白检测"""
    test_text = """
合同编号：________
甲方名称：北京XX公司
乙方名称：〔待填写〕
服务期限：3年
服务费用：XXX元/月
联系电话：____________
联系地址：北京市朝阳区______号
项目名称：XXXXXXXX
身份证号：〔待填写〕
年龄：岁以下
"""

    print("=" * 60)
    print("测试纯文本空白检测")
    print("=" * 60)

    # 模拟从文本提取候选
    lines = test_text.strip().split('\n')
    candidates = []

    for line_num, line in enumerate(lines, 1):
        if '：' in line:
            parts = line.split('：', 1)
            if len(parts) == 2:
                field = parts[0]
                value = parts[1].strip()

                # 检查是否是空白模式
                if any(x in value for x in ['___', 'XXX', '〔待填写〕', '岁']):
                    candidates.append({
                        "field": field,
                        "position": f"测试文本第{line_num}行",
                        "current": value[:30],
                        "context": line[:80],
                        "rule": "test",
                        "chunk_title": "测试文本",
                        "chunk_type": "text"
                    })

    print(f"\n规则提取到 {len(candidates)} 个候选项:")
    for c in candidates:
        print(f"  - {c['field']}: {c['current']}")

    # 模拟AI审核阶段（需要API key）
    try:
        contract_text = test_text
        high, medium, low = blank_detector_v4._verify_candidates(
            candidates, contract_text, "测试合同"
        )

        print(f"\nAI审核结果:")
        print(f"  高置信度 ({len(high)}个): {[c['field'] for c in high]}")
        print(f"  中置信度 ({len(medium)}个): {[c['field'] for c in medium]}")
        print(f"  低置信度 ({len(low)}个): {[c['field'] for c in low]}")

    except Exception as e:
        print(f"\nAI审核阶段出错（可能是API Key未配置）: {e}")


def test_with_file(filename: str):
    """测试从文件检测"""
    print("=" * 60)
    print(f"测试文件空白检测: {filename}")
    print("=" * 60)

    try:
        with open(filename, 'rb') as f:
            content = f.read()

        result = blank_detector_v4.detect(content, filename, "")

        print(f"\n检测结果:")
        print(f"  总计: {result['total']} 个空白项")
        print(f"  高置信度: {len(result['high_confidence'])} 个")
        print(f"  中置信度: {len(result['medium_confidence'])} 个")
        print(f"  低置信度: {len(result['low_confidence'])} 个")

        if result['high_confidence']:
            print(f"\n高置信度空白项:")
            for blank in result['high_confidence']:
                print(f"  - {blank['field']}: {blank['current']} ({blank['position']})")

        if result['medium_confidence']:
            print(f"\n中置信度空白项（需人工复核）:")
            for blank in result['medium_confidence']:
                print(f"  - {blank['field']}: {blank['current']} ({blank['position']})")

    except FileNotFoundError:
        print(f"文件不存在: {filename}")
    except Exception as e:
        print(f"检测出错: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    print("V4 空白项检测器测试\n")

    # 测试1: 纯文本
    test_with_text()

    # 测试2: 如果提供了文件参数，测试文件
    if len(sys.argv) > 1:
        test_with_file(sys.argv[1])
    else:
        print("\n提示: 可以提供文件名作为参数进行文件测试")
        print("例如: python test_blank_v4.py test_contract.docx")
