import argparse
from datetime import datetime
import json
import os
import socket
import sys

from . import __version__
from .clipboard import copy_to_clipboard
from .forwarding import collect_forwarding
from .models import Report
from .render import render
from .windows import collect_listeners


def _port(value: str) -> int:
    try:
        port = int(value, 10)
    except ValueError as error:
        raise argparse.ArgumentTypeError("端口必须是 1–65535 的整数") from error
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口必须是 1–65535 的整数")
    return port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="portdoc",
        description="Windows 只读端口诊断：监听端口、进程、PID、路径及转发线索。",
        epilog="示例：portdoc 8200 8226 | portdoc --protocol udp --json | portdoc --copy",
    )
    parser.add_argument("ports", nargs="*", type=_port, metavar="PORT", help="只显示指定 TCP/UDP 端口，可传多个")
    parser.add_argument("--protocol", choices=("tcp", "udp", "all"), default="tcp", help="协议，默认 tcp")
    parser.add_argument("--json", action="store_true", help="输出 JSON，便于脚本处理")
    parser.add_argument("--copy", action="store_true", help="将诊断报告复制到 Windows 剪贴板")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if os.name != "nt":
        parser.error("Portdoc 仅支持 Windows")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    requested_ports = sorted(set(args.ports))
    listeners, warnings = collect_listeners()
    listeners = [
        item
        for item in listeners
        if (args.protocol == "all" or item.protocol == args.protocol)
        and (not requested_ports or item.port in requested_ports)
    ]
    forwarding = collect_forwarding()
    report = Report(
        generated_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        hostname=socket.gethostname(),
        version=__version__,
        listeners=listeners,
        requested_ports=requested_ports,
        forwarding=forwarding,
        warnings=warnings,
    )
    output = json.dumps(report.to_dict(), ensure_ascii=False, indent=2) if args.json else render(report)
    print(output)

    if args.copy:
        try:
            copy_to_clipboard(output)
        except (OSError, ValueError) as error:
            print(f"警告：报告已输出，但复制到剪贴板失败：{error}", file=sys.stderr)
            return 1
        print("诊断报告已复制到剪贴板。", file=sys.stderr)
    if requested_ports and not listeners:
        return 2
    return 0
