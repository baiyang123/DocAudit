# Tesseract OCR 安装指南

## 问题说明

系统使用 Tesseract OCR 来识别图片中的文字。如果上传图片时报错 "tesseract is not installed"，说明您的系统上没有安装 Tesseract OCR 引擎。

## Windows 安装步骤

### 方法 1：使用安装程序（推荐）

1. 下载 Tesseract OCR 安装程序：
   - 访问：https://github.com/UB-Mannheim/tesseract/wiki
   - 下载最新版本的 Windows installer（如 `tesseract-ocr-w64-setup-5.3.x.exe`）

2. 运行安装程序：
   - 默认安装路径：`C:\Program Files\Tesseract-OCR`
   - **重要**：勾选 "Chinese (Simplified)" 语言包以支持中文识别

3. 添加到系统 PATH（可选）：
   - 将 `C:\Program Files\Tesseract-OCR` 添加到系统环境变量 PATH
   - 或重启服务后代码会自动检测该路径

### 方法 2：使用包管理器

**使用 Chocolatey：**
```powershell
choco install tesseract
```

**使用 Scoop：**
```powershell
scoop install tesseract
```

## Docker 环境

Dockerfile 已经配置好自动安装 Tesseract，重新构建镜像即可：

```bash
docker build -_t docaudit .
docker run -p 8000:8000 docaudit
```

## Linux 环境

```bash
# Ubuntu/Debian
sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim

# CentOS/RHEL
sudo yum install tesseract tesseract-langpack-chi-sim
```

## 验证安装

安装完成后，在命令行运行：

```bash
tesseract --version
```

应该看到类似输出：
```
tesseract 5.3.x
 leptonica-1.xx.x
  libgif 5.2.x : libjpeg 8.x (libjpeg-turbo 2.x) : libpng 1.x.x : libtiff 4.x.x
 zlib 1.x.x : libwebp 1.x.x
 Found 2 languages
```

## 常见问题

**Q: 安装后仍然报错找不到 tesseract？**
A: 重启 Python 服务或添加安装路径到系统 PATH 环境变量。

**Q: 中文识别不准确？**
A: 确保安装了 `chi_sim`（简体中文）语言包。

**Q: 移动端上传图片报错？**
A: 某些移动浏览器可能不支持文件上传，请使用桌面端或尝试其他浏览器。
