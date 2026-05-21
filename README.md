# 合同智能审核系统

基于 AI 的合同智能审核平台，支持模板校验、空白检测、风险审核和在线修改。

## 功能特性

### 核心功能

| 功能 | 说明 |
|------|------|
| **模板校验** | 支持上传合同模板，自动校验上传合同是否使用正确模板（可跳过） |
| **空白检测** | 规则引擎 + AI 双重检测，精准识别合同中待填写的空白项 |
| **风险审核** | AI 智能分析合同条款，识别潜在风险并给出修改建议 |
| **智能切分** | 自动将长合同切分为多个片段，并发审核提升效率 |
| **在���修改** | 直接在网页上编辑合同内容，实时保存并下载 |
| **流式展示** | 实时显示审核进度和结果，无需等待 |

### 支持格式

- **.docx** - 完整功能支持（模板校验、空白检测、在线编辑）
- **.pdf** - 审核功能支持
- **图片** (.jpg/.png) - OCR识别后审核

## 快速开始

### 环境要求

- Python 3.8+
- DeepSeek API Key

### 安装部署

```bash
# 1. 克隆项目
git clone <repository-url>
cd DocAudit

# 2. 创建虚拟环境
python -m venv venv

# 3. 激活虚拟环境
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# 4. 安装依赖
pip install -r requirements.txt

# 5. 配置环境变量
# 复制 .env.example 并填入 DeepSeek API Key
```

### 环境变量配置

创建 `.env` 文件：

```env
DEEPSEEK_API_KEY=your_api_key_here
```

### 启动服务

```bash
python main.py
```

服务启动后访问：http://localhost:8000

## Docker 部署（推荐）

### 快速启动

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入 DEEPSEEK_API_KEY

# 2. 启动服务
docker-compose up -d

# 3. 查看日志
docker-compose logs -f

# 4. 停止服务
docker-compose down
```

### 自定义端口

修改 `docker-compose.yml` 中的端口映射：

```yaml
ports:
  - "8080:8000"  # 宿主机端口:容器端口
```

### 数据持久化

以下目录已挂载到宿主机：

- `./templates/contract_templates` - 合同模板文件
- `./temp` - 临时文件目录

### 使用 Nginx 反向代理

配置 Nginx：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 300s;
    }
}
```

### 传统部署方式

<details>
<summary>点击展开 Supervisor / systemd 部署方式</summary>

#### Supervisor 部署

```bash
# 安装
sudo apt-get install supervisor

# 创建配置文件 /etc/supervisor/conf.d/doc-audit.conf
[program:doc-audit]
directory=/path/to/DocAudit
command=/path/to/DocAudit/venv/bin/python main.py
user=www-data
autostart=true
autorestart=true
stderr_logfile=/var/log/doc-audit.err.log
stdout_logfile=/var/log/doc-audit.out.log

# 启动
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start doc-audit
```

#### systemd 部署

创建服务文件 `/etc/systemd/system/doc-audit.service`：

```ini
[Unit]
Description=Doc Audit Service
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/path/to/DocAudit
Environment="PATH=/path/to/DocAudit/venv/bin"
ExecStart=/path/to/DocAudit/venv/bin/python main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

启动服务：

```bash
sudo systemctl daemon-reload
sudo systemctl start doc-audit
sudo systemctl enable doc-audit
```
</details>

## 项目结构

```
DocAudit/
├── main.py                 # FastAPI 主入口
├── audit_engine.py         # AI 审核引擎
├── blank_detector_v2.py    # 空白检测（规则+AI）
├── template_manager.py     # 模板管理
├── template_validator.py   # 模板校验
├── document_parser.py      # 文档解析
├── document_editor.py      # 文档编辑
├── docx_preview.py         # 文档预览
├── rules.py                # 规则引擎
├── config.py               # 配置文件
├── requirements.txt        # 依赖列表
├── templates/
│   ├── index.html         # 前端页面
│   └── contract_templates/ # 合同模板目录
└── temp/                   # 临时文件目录
```

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/` | GET | 首页 |
| `/api/templates` | GET | 获取模板列表 |
| `/api/audit/stream` | POST | 流式审核合同 |
| `/api/document/preview` | POST | 文档预览 |
| `/api/document/modify` | POST | 修改文档 |
| `/api/document/download` | GET | 下载文档 |

## 注意事项

1. **API Key 安全**：请妥善保管 DeepSeek API Key，不要提交到代码仓库
2. **文件大小限制**：默认最大支持 10MB 文件上传
3. **临时文件清理**：temp 目录下的临时文件会定期清理
4. **并发处理**：AI 审核最多 4 个片段并发，避免 API 限流

## 许可证

Copyright © 2024
