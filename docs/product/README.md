# 合同智能审核系统

基于 AI 的合同智能审核平台，支持模板校验、空白检测、风险审核和在线修改。

## 功能特性

### 核心功能

| 功能 | 说明 |
|------|------|
| **模板校验** | 支持上传合同模板，自动校验上传合同是否使用正确模板（可跳过） |
| **空白检测** | 规则引擎 + AI 双重检测，精准识别合同中待填写的空白项 |
| **风险审核** | AI 智能分析合同条款，识别潜在风险并给出修改建议 |
| **公司验证** | 集成天眼查API，验证合同主体公司名称是否与工商信息一致 |
| **智能切分** | 自动将长合同切分为多个片段，并发审核提升效率 |
| **在线修改** | 直接在网页上编辑合同内��，实时保存并下载 |
| **流式展示** | 实时显示审核进度和结果，无需等待 |

### 支持格式

- **.docx** - 完整功能支持（模板校验、空白检测、在线编辑）
- **.pdf** - 审核功能支持
- **图片** (.jpg/.png) - OCR识别后审核

---

## 使用方式

### 快速开始

1. **打开系统**：访问 `http://your-server:port`
2. **选择审核方式**：
   - **📋 使用模板审核**：选择合同模板 → 系统校验模板 + 应用对应规则
   - **⚖️ 仅规则审核**：选择规则分类 → 跳过模板校验，仅使用规则审核

### 操作流程

#### 方式一：模板 + 规则审核

```
Step 1: 选择模板
  ↓
  选择分类（厂房定制类/物业类/工程类/租赁类）
  ↓
  选择具体模板
  ↓
Step 2: 上传合同
  ↓
  拖拽或点击上传 .docx 文件
  ↓
  系统自动审核：
    • 模板校验
    • 空白检测
    • 规则审核
    • AI 风险分析
    • 公司名称验证
  ↓
Step 3: 查看结果
  ↓
  🔍 待填写项 - 点击跳转定位
  ⚠️ 风险提示 - 查看修改建议
  🏢 公司验证 - 查看工商信息
  📋 总体意见 - AI 综合评估
  ↓
  在线编辑或下载修改
```

#### 方式二：仅规则审核

```
Step 1: 选择规则分类
  ↓
  点击选择：
  • 🏭 厂房定制类
  • 🧹 物业类
  • 🛡️ 保安类
  ↓
  确认并继续
  ↓
Step 2: 上传合同
  ↓
  跳过模板校验，直接进行：
  • 空白检测
  • 规则审核
  • AI 风险分析
  ↓
Step 3: 查看结果（同上）
```

### 审核进度说明

| 步骤 | 图标 | 说明 |
|------|------|------|
| 模板校验 | 📋 | 校验合同是否使用正确模板（仅模板模式） |
| 文本提取 | 📄 | 提取合同文本内容 |
| 规则审核 | ⚖️ | 按选定规则分类进行规则审核 |
| 空白检测 | 🔍 | AI 检测待填写的空白项 |
| 智能切分 | ✂️ | 将长合同切分为多个片段 |
| AI 审核 | 🤖 | 并发审核各个片段 |
| 生成报告 | 📊 | 汇总生成审核报告 |

### 在线编辑功能

1. **点击待填写项**：自动跳转到文档对应位置
2. **直接编辑内容**：点击文档内容即可编辑
3. **自动保存**：编辑失焦后自动保存
4. **重新审核**：点击"再次审核"基于修改后的内容重新分析
5. **下载文档**：确认无误后下载修改后的文档

### 规则分类说明

| 分类 | 适用合同 | 规则文件 |
|------|----------|----------|
| 厂房定制类 | 厂房定制/销售合同、补充协议 | `rules/厂房定制类.json` |
| 物业类 | 物业服务合同、补充协议 | `rules/物业类.json` |
| 保安类 | 保安服务合同、补充协议 | `rules/保安类.json` |
| 默认规则 | 通用合同 | `rules/default.json` |

### 文件格式说明

| 格式 | 模板校验 | 空白检测 | 在线编辑 |
|------|----------|----------|----------|
| .docx | ✅ | ✅ | ✅ |
| .pdf | ❌ | ✅ | ❌ |
| .jpg/.png | ❌ | OCR | ❌ |

---

## 部署方式

### 方式一：Docker 部署（推荐）

#### 前置要求

- Docker 20.10+
- Docker Compose 2.0+

#### 部署步骤

```bash
# 1. 克隆项目
git clone http://git.liando.cn/baiy/docaudit.git
cd DocAudit

# 2. 配置环境变量
# 创建 .env 文件，填入 DeepSeek API Key
cat > .env << EOF
DEEPSEEK_API_KEY=your_api_key_here
TIANYANCHA_API_TOKEN=your_tianyancha_token_here  # 天眼查API（可选）
EOF

# 3. 启动服务
docker-compose up -d

# 4. 查看日志
docker-compose logs -f

# 5. 停止服务
docker-compose down
```

#### 自定义配置

修改 `docker-compose.yml` 中的配置：

```yaml
services:
  doc-audit:
    ports:
      - "8080:8000"  # 修改宿主机端口
```

#### 数据持久化

已挂载目录：
- `./templates/contract_templates` - 合同模板
- `./temp` - 临时文件

---

### 方式二：传统部署

#### 前置要求

- Python 3.8+
- pip

#### 部署步骤

```bash
# 1. 克隆项目
git clone http://git.liando.cn/baiy/docaudit.git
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
# 创建 .env 文件
cat > .env << EOF
DEEPSEEK_API_KEY=your_api_key_here
TIANYANCHA_API_TOKEN=your_tianyancha_token_here  # 天眼查API（可选，用于公司名称验证）
ENABLE_COMPANY_VALIDATION=true  # 是否启用公司名称验证
EOF

# 6. 启动服务（测试）
python main.py
```

服务启动后访问：http://localhost:8000

#### 后台运行（systemd）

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
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启动服务：

```bash
# 重载配置
sudo systemctl daemon-reload

# 启动服务
sudo systemctl start doc-audit

# 开机自启
sudo systemctl enable doc-audit

# 查看状态
sudo systemctl status doc-audit

# 查看日志
sudo journalctl -u doc-audit -f
```

#### 后台运行（Supervisor）

安装 Supervisor：

```bash
sudo apt-get install supervisor
```

创建配置文件 `/etc/supervisor/conf.d/doc-audit.conf`：

```ini
[program:doc-audit]
directory=/path/to/DocAudit
command=/path/to/DocAudit/venv/bin/python main.py
user=www-data
autostart=true
autorestart=true
stderr_logfile=/var/log/doc-audit.err.log
stdout_logfile=/var/log/doc-audit.out.log
```

启动服务：

```bash
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start doc-audit
```

---

### Nginx 反向代理（可选）

配置 Nginx：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    client_max_body_size 10M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 300s;
        proxy_buffering off;
    }
}
```

---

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
├── tianyancha_client.py    # 天眼查API客户端
├── company_validator.py    # 公司名称验证器
├── requirements.txt        # 依赖列表
├── Dockerfile              # Docker 镜像
├── docker-compose.yml      # Docker 编排
├── templates/
│   ├── index.html         # 前端页面
│   └── contract_templates/ # 合同模板目录
├── test/                   # 测试文档
├── docs/                   # 文档目录
│   └── TIANYANCHA_SETUP.md # 天眼查API配置说明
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
