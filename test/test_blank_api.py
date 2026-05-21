# test_blank_api.py
"""
测试 V4 空白项检测 API
"""
import requests
import sys


def test_v4_api(file_path: str):
    """测试 /api/blank/v4/detect 接口"""
    url = "http://localhost:8000/api/blank/v4/detect"

    # 推断合同类型
    contract_type = ""
    if "保安" in file_path:
        contract_type = "保安服务合同"
    elif "物业" in file_path:
        contract_type = "物业服务合同"
    elif "租赁" in file_path:
        contract_type = "租赁合同"

    print(f"测试 V4 空白项检测 API")
    print(f"文件: {file_path}")
    print(f"合同类型: {contract_type or '自动推断'}")
    print("-" * 60)

    try:
        with open(file_path, 'rb') as f:
            files = {'file': (file_path.split('/')[-1], f, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')}
            data = {'contract_type': contract_type} if contract_type else {}

            print(f"发送请求到 {url} ...")
            response = requests.post(url, files=files, data=data, timeout=120)

            if response.status_code == 200:
                result = response.json()

                print(f"\n检测结果:")
                print(f"  总计: {result['total']} 个空白项")
                print(f"  高置信度: {result['summary']['high']} 个")
                print(f"  中置信度: {result['summary']['medium']} 个")
                print(f"  低置信度: {result['summary']['low']} 个")

                # 显示高置信度空白项
                high_conf = [b for b in result['blanks'] if b['confidence'] == '高']
                if high_conf:
                    print(f"\n高置信度空白项 (共{len(high_conf)}个):")
                    for i, blank in enumerate(high_conf[:10], 1):  # 只显示前10个
                        print(f"  {i}. {blank['field']}: {blank['current'][:30]} ({blank['position']})")
                    if len(high_conf) > 10:
                        print(f"  ... 还有 {len(high_conf) - 10} 个")

                # 显示中置信度空白项
                medium_conf = [b for b in result['blanks'] if b['confidence'] == '中']
                if medium_conf:
                    print(f"\n中置信度空白项/需人工复核 (共{len(medium_conf)}个):")
                    for i, blank in enumerate(medium_conf[:10], 1):
                        print(f"  {i}. {blank['field']}: {blank['current'][:30]} ({blank['position']})")
                    if len(medium_conf) > 10:
                        print(f"  ... 还有 {len(medium_conf) - 10} 个")

                return result
            else:
                print(f"请求失败: {response.status_code}")
                print(f"错误信息: {response.text}")
                return None

    except FileNotFoundError:
        print(f"文件不存在: {file_path}")
        return None
    except requests.exceptions.ConnectionError:
        print("无法连接到服务器，请确保服务正在运行 (python main.py)")
        return None
    except Exception as e:
        print(f"测试出错: {e}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python test_blank_api.py <文件路径> [合同类型]")
        print("\n示例:")
        print("  python test_blank_api.py contract.docx")
        print("  python test_blank_api.py security.docx 保安服务合同")
        sys.exit(1)

    file_path = sys.argv[1]
    test_v4_api(file_path)
