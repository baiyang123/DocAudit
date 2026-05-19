# main.py
import time
import os
import asyncio
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from audit_engine import audit_contract, audit_contract_stream_with_rules, audit_contract_chunked_stream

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
        print(f"[INFO] 成功加载前端页面，大小：{len(html_content)} 字符")
        return HTMLResponse(content=html_content)
    except FileNotFoundError:
        print(f"[ERROR] 前端页面不存在：{TEMPLATE_PATH}")
        raise HTTPException(status_code=404, detail="前端页面文件不存在")

@app.post("/upload", response_class=HTMLResponse)
async def upload_file(file: UploadFile = File(...)):
    start_time = time.time()
    print(f"\n[INFO] 收到文件上传请求：{file.filename} (类型：{file.content_type})")
    
    content = await file.read()
    print(f"[INFO] 读取文件内容，大小：{len(content)} 字节")
    
    try:
        print(f"[INFO] 开始审核合同...")
        result_text = audit_contract(content, file.filename)
        elapsed = time.time() - start_time
        print(f"[INFO] 审核完成，耗时：{elapsed:.2f} 秒")
        print(f"[INFO] 审核结果长度：{len(result_text)} 字符")
        # 将换行符转为<br>以便在 HTML 中显示
        result_html = result_text.replace("\n", "<br>")
        return result_html
    except HTTPException as e:
        print(f"[ERROR] HTTP 异常：{e.status_code} - {e.detail}")
        raise e
    except Exception as e:
        print(f"[ERROR] 未知错误：{str(e)}")
        raise HTTPException(status_code=500, detail=f"处理文件时发生未知错误：{str(e)}")

async def generate_stream(file_content: bytes, filename: str):
    try:
        for chunk in audit_contract_stream_with_rules(file_content, filename):
            yield chunk
            await asyncio.sleep(0)
    except HTTPException as e:
        yield f"<span style='color: red;'>错误：{e.detail}</span>"
    except Exception as e:
        yield f"<span style='color: red;'>未知错误：{str(e)}</span>"

@app.post("/upload/stream")
async def upload_file_stream(file: UploadFile = File(...)):
    print(f"\n[INFO] 收到流式文件上传请求：{file.filename} (类型：{file.content_type})")
    content = await file.read()
    print(f"[INFO] 读取文件内容，大小：{len(content)} 字节")
    return StreamingResponse(generate_stream(content, file.filename), media_type="text/html")

async def generate_chunked_stream(file_content: bytes, filename: str):
    try:
        for chunk in audit_contract_chunked_stream(file_content, filename):
            yield chunk
            await asyncio.sleep(0)
    except HTTPException as e:
        yield f"<span style='color: red;'>错误：{e.detail}</span>"
    except Exception as e:
        yield f"<span style='color: red;'>未知错误：{str(e)}</span>"

@app.post("/upload/chunked")
async def upload_file_chunked(file: UploadFile = File(...)):
    print(f"\n[INFO] 收到分拆审核请求：{file.filename} (类型：{file.content_type})")
    content = await file.read()
    print(f"[INFO] 读取文件内容，大小：{len(content)} 字节")
    return StreamingResponse(generate_chunked_stream(content, file.filename), media_type="text/html")

if __name__ == "__main__":
    print("[INFO] 启动合同审核服务...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
