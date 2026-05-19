# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# DeepSeek API 配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"

# 联东业务经验知识库（可直接修改，也可后续改为读取外部文件）
LIANDONG_KNOWLEDGE = """
联东园区合同特别风险：
1. 物业费标准：联东园区物业费通常为XX元/平米/月，合同中若偏离该标准需特别关注。
2. 续约租金涨幅：联东经验中，续约租金涨幅每年不宜超过5%。
3. 转租条款：转租需获得联东书面同意，否则视为违约。
4. 装修押金：装修押金通常不超过2个月物业费。
"""