# run.py
"""
DocAudit 启动入口
"""
import uvicorn
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    # 只监控核心目录��避免扫描 archive/ 等目录中的 node_modules
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=["app", "templates"]
    )
