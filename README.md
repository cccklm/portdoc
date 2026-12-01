# Portdoc

[![CI](https://github.com/cccklm/portdoc/actions/workflows/ci.yml/badge.svg)](https://github.com/cccklm/portdoc/actions/workflows/ci.yml)
[![Release](https://github.com/cccklm/portdoc/actions/workflows/release.yml/badge.svg)](https://github.com/cccklm/portdoc/actions/workflows/release.yml)

**Windows 只读端口诊断器。** 查看监听端口、进程、PID、可执行文件路径，以及 Windows 端口转发、Docker 发布端口和 WSL 线索。

不扫描网络，不发起连接，不修改系统配置，不结束进程。默认只枚举监听端口，不输出普通外连记录。

## 功能

- 同时检查 TCP/UDP、IPv4/IPv6，默认显示 TCP。
- 用 PID 反查进程名和完整可执行文件路径。
- 识别 `netsh interface portproxy` 转发规则。
- 读取 Docker CLI 的已发布端口；Docker 未启动时给出提示，不影响诊断。
- 列出 WSL 发行版，并明确说明 NAT 模式下无法可靠判断某个端口属于哪个发行版。
- 支持中文表格、JSON、剪贴板复制。
- Windows API 不可用时，回退到只读 `netstat -ano`，并在结果中说明。

## 下载

从 [Releases](../../releases) 下载 `portdoc-windows-x64.zip`，解压后运行 `portdoc.exe`，无需安装 Python。

## 使用

```powershell
# 所有 TCP 监听端口
portdoc

# 检查指定端口
portdoc 3000 5173 8080

# TCP + UDP
portdoc --protocol all

# 只检查 UDP
portdoc --protocol udp

# JSON，适合脚本处理
portdoc 8080 --json

# 输出报告并复制到剪贴板
portdoc 8080 --copy

# 在 PowerShell 中提升权限（仅查询，不修改配置）
Start-Process -FilePath ".\portdoc.exe" -Verb RunAs -Wait
```

JSON 示例：

```json
{
  "generated_at": "2026-12-01T12:00:00+08:00",
  "hostname": "MY-PC",
  "version": "0.1.0",
  "listeners": [
    {
      "protocol": "tcp",
      "address": "0.0.0.0",
      "port": 8080,
      "pid": 1234,
      "process": "node.exe",
      "path": "C:\\Program Files\\nodejs\\node.exe",
      "process_error": null
    }
  ],
  "requested_ports": [8080],
  "forwarding": {
    "portproxy": [],
    "docker": [],
    "wsl_distributions": [],
    "notes": []
  },
  "warnings": []
}
```

退出码：`0` 成功；`1` 剪贴板失败等运行错误；`2` 参数错误或指定端口没有监听者。

## 从源码运行

要求：Windows 10/11、Python 3.10+。没有第三方运行时依赖。

```powershell
git clone https://github.com/cccklm/portdoc.git
cd portdoc
$env:PYTHONPATH = Join-Path $PWD "src"
python -m portdoc 8080
python -m unittest discover -s tests -v
```

也可以安装命令行入口：

```powershell
python -m pip install .
portdoc --version
```

## 自行构建 EXE

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

构建输出为 `dist/portdoc.exe` 和 `dist/portdoc-windows-x64.zip`。脚本使用项目内虚拟环境和 D 盘临时目录，不安装全局 Python 包。

## 适用边界

- 报告中的进程路径是执行时的本地信息，分享前请检查用户名、公司路径、容器名等敏感内容。
- 受权限保护的进程可能只能显示 PID，不能显示名称或路径；可提升权限后重试。
- `docker ps` 只读取正在运行的容器。Docker Desktop 使用 WSL 后端时，主机 `docker ps` 不显示 WSL 发行版内部容器的端口映射。
- 同一端口出现在多个地址或进程上可能是地址复用，不一定是冲突。
- 没有管理员权限也能运行，但部分进程路径可能不可见。

## 发布检查

- 更新 `pyproject.toml` 中的版本号和 GitHub 地址。
- 运行测试并构建 Windows x64 包。
- 在干净的 Windows 环境解压运行，验证无需 Python。
- 创建版本标签并上传 Release，附上 SHA-256 校验值。
- 发布前检查 README、示例和压缩包，确保没有本机路径或敏感信息。

## 许可

[MIT](LICENSE)。
