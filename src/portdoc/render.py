import unicodedata

from .models import Report


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)


def pad(text: str, width: int) -> str:
    return text + " " * max(0, width - display_width(text))


def _format_rows(headers: list[str], rows: list[list[str]]) -> list[str]:
    widths = [display_width(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], display_width(value))
    lines = ["  ".join(pad(header, widths[index]) for index, header in enumerate(headers))]
    lines.append("  ".join("-" * width for width in widths))
    lines.extend("  ".join(pad(value, widths[index]) for index, value in enumerate(row)) for row in rows)
    return lines


def render(report: Report) -> str:
    lines = [
        "Portdoc — Windows 只读端口诊断",
        f"时间：{report.generated_at}    主机：{report.hostname}    版本：{report.version}",
    ]
    if report.requested_ports:
        lines.append("筛选端口：" + ", ".join(str(port) for port in report.requested_ports))
    lines.append("")

    listeners = report.listeners
    if listeners:
        rows = []
        for item in listeners:
            process = item.process or "未知"
            if item.pid is None:
                process += "（PID 不可用）"
            elif item.process is None:
                process += f"（{item.process_error or '未知进程'}）"
            rows.append(
                [
                    item.protocol.upper(),
                    f"{item.address}:{item.port}",
                    str(item.pid) if item.pid is not None else "-",
                    process,
                    item.path or "-",
                ]
            )
        lines.append(f"监听端口（{len(listeners)} 条）")
        lines.extend(_format_rows(["协议", "本地地址", "PID", "进程", "可执行文件路径"], rows))
    else:
        lines.append("未发现匹配的监听端口。")

    occupied: dict[tuple[str, int], set[tuple[str, int | None]]] = {}
    for item in listeners:
        occupied.setdefault((item.protocol, item.port), set()).add((item.address, item.pid))
    multiple = sorted(key for key, owners in occupied.items() if len(owners) > 1)
    if multiple:
        lines.append("")
        lines.append("注意：以下协议/端口存在多个监听地址或进程，可能是地址复用，不一定代表冲突：")
        lines.extend(f"  - {protocol.upper()} {port}：{len(owners)} 个地址/进程组合" for (protocol, port), owners in multiple)

    lines.append("")
    lines.append("端口转发")
    if report.forwarding.portproxy:
        rows = [
            [item.protocol, f"{item.listen_address}:{item.listen_port}", f"{item.connect_address}:{item.connect_port}"]
            for item in report.forwarding.portproxy
        ]
        lines.extend(_format_rows(["类型", "监听", "转发目标"], rows))
    else:
        lines.append("  portproxy：未发现规则")
    if report.forwarding.docker:
        rows = [
            [item.container_name, f"{item.host_address}:{item.host_port}", f"{item.container_port}/{item.protocol}"]
            for item in report.forwarding.docker
        ]
        lines.extend(_format_rows(["Docker 容器", "宿主机映射", "容器端口"], rows))
    else:
        lines.append("  Docker：未发现已发布端口")
    lines.append("  WSL 发行版：" + (", ".join(report.forwarding.wsl_distributions) or "未检测到"))

    notes = report.forwarding.notes + report.warnings
    if notes:
        lines.append("")
        lines.append("提示")
        lines.extend(f"  - {note}" for note in dict.fromkeys(notes))

    lines.append("")
    lines.append("仅查询监听状态与转发信息；不修改系统配置，不结束进程。路径或进程名未知时请提升权限后重试。")
    return "\n".join(lines)
