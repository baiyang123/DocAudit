# main.py
import time
import os
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from audit_engine import audit_contract

app = FastAPI()

# 允许跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_PATH = os.path.join(BASE_DIR, "templates", "index.html")

@app.get("/", response_class=HTMLResponse)
async def root():
    print(f"[INFO] 收到首页请求")
    try:
        with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
            html_content = f.read()
        print(f"[INFO] 成功加载前端页面，大小: {len(html_content)} 字符")
        return HTMLResponse(content=html_content)
    except FileNotFoundError:
        print(f"[ERROR] 前端页面不存在: {TEMPLATE_PATH}")
        raise HTTPException(status_code=404, detail="前端页面文件不存在")

@app.post("/upload", response_class=HTMLResponse)
async def upload_file(file: UploadFile = File(...)):
    start_time = time.time()
    print(f"\n[INFO] 收到文件上传请求: {file.filename} (类型: {file.content_type})")
    
    content = await file.read()
    print(f"[INFO] 读取文件内容，大小: {len(content)} 字节")
    
    try:
        print(f"[INFO] 开始审核合同...")
        result_text = audit_contract(content, file.filename)
        elapsed = time.time() - start_time
        print(f"[INFO] 审核完成，耗时: {elapsed:.2f} 秒")
        print(f"[INFO] 审核结果长度: {len(result_text)} 字符")
        # 将换行符转为<br>以便在HTML中显示
        result_html = result_text.replace("\n", "<br>")
        return result_html
    except HTTPException as e:
        print(f"[ERROR] HTTP异常: {e.status_code} - {e.detail}")
        raise e
    except Exception as e:
        print(f"[ERROR] 未知错误: {str(e)}")
        raise HTTPException(status_code=500, detail=f"处理文件时发生未知错误：{str(e)}")

if __name__ == "__main__":
    print("[INFO] 启动合同审核服务...")
    uvicorn.run(app, host="0.0.0.0", port=8000)