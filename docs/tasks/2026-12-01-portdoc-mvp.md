# Portdoc MVP 任务记录

## 开工

- 仓库：`D:\Codex\windows-port-doctor`（新建，未初始化 Git）
- 分支：无
- 起始 HEAD：无
- 已有未提交改动：无
- 批准范围：用户在“Windows 只读端口诊断器”方案下回复“做这个”。该对话为本次实施范围的唯一批准依据，不构成上传、提交或发布授权。

## 目标

交付一个可发布到 GitHub 的 Windows 只读端口诊断工具，包含监听端口、进程、PID、路径、转发线索、一键复制、JSON 输出和独立 EXE 构建能力。

## 关键决策

- Python 标准库实现，运行无第三方依赖；PyInstaller 仅用于构建。
- 默认 TCP；UDP 需显式选择。仅监听状态，不输出普通外连。
- Docker/WSL 查询失败只记录提示，不阻断基础诊断。
- WSL 发行版与 Windows 端口不做不可靠的归属推断。
- 权限不足或进程退出时保留 PID 并说明未知原因。

## 审核与修复

- 自测发现本机 Windows API 返回错误 87，增加只读 netstat 回退，并在报告说明回退原因。
- 修正 Windows 网络字节序端口解析、IPv4 地址字节序和二进制表偏移测试。
- 修正中文表格宽度计算与 UTF-8 输出。

## 验证记录

- `python -m unittest discover -s tests -v`：12 项测试通过。
- `python -m portdoc 8200 8226 --protocol all`：成功列出本机两个监听端口。
- `python -m portdoc 65534 --json`：无匹配监听，退出码 2，JSON 结构有效。
- `powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1`：构建成功，生成 `dist/portdoc.exe`（7,245,745 字节）和 `dist/portdoc-windows-x64.zip`。
- 修复 PyInstaller 顶层入口相对导入失败，新增 `src/portdoc_exe.py` 后重新构建成功。
- `dist/portdoc.exe --version`：输出 `portdoc 0.1.0`。
- `dist/portdoc.exe 8200 8226 --protocol all`：成功列出两个监听端口，退出码 0。
- `dist/portdoc.exe 65534 --json`：无匹配监听，退出码 2，JSON 可解析。
- `dist/portdoc.exe 8200 --copy`：退出码 0，读取系统剪贴板验证报告内容通过。
- 干净 Windows 环境验证：未执行（当前验证仍依赖本机 Windows 系统组件；EXE 本身不需要 Python）。
- 最终 EXE SHA-256：`06D8CD3D9476AB9FB1B83DDFC211B8C12EAC79BB1B77101357382E46ECFE67B3`。
- 最终 ZIP SHA-256：`0376D7C9E94FADC525EE7276FF01DC1E5FE2B81B4C6EA726CB586C19919C92CF`。
- GitHub 上传、提交和 Release：未执行，需另行授权。
