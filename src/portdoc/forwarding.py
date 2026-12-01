import ipaddress
import json
import os
import re
import subprocess

from .models import DockerPort, Forwarding, PortProxy


_IPV4 = r"(?:\d{1,3}\.){3}\d{1,3}"
_IPV6 = r"(?:\[[0-9A-Fa-f:%]+\]|[0-9A-Fa-f:%]+)"
_PORT_PROXY_ROW = re.compile(
    rf"^\s*({_IPV4}|{_IPV6})\s+(\d+)\s+({_IPV4}|{_IPV6})\s+(\d+)\s*$"
)
_DOCKER_PORT = re.compile(
    rf"^\s*({_IPV4}|{_IPV6}):(\d+)->(\d+)/(tcp|udp)\s*$"
)


def parse_portproxy(output: str, protocol: str) -> list[PortProxy]:
    entries = []
    for line in output.splitlines():
        match = _PORT_PROXY_ROW.match(line)
        if not match:
            continue
        listen_address, listen_port, connect_address, connect_port = match.groups()
        try:
            ipaddress.ip_address(listen_address.strip("[]"))
            ipaddress.ip_address(connect_address.strip("[]"))
        except ValueError:
            continue
        if not (0 < int(listen_port) <= 65535 and 0 < int(connect_port) <= 65535):
            continue
        entries.append(PortProxy(protocol, listen_address, int(listen_port), connect_address, int(connect_port)))
    return entries


def parse_docker_ports(output: str) -> list[DockerPort]:
    entries = []
    for line in output.splitlines():
        if not line.strip():
            continue
        try:
            container = json.loads(line)
            ports = container.get("Ports", "")
        except (json.JSONDecodeError, AttributeError):
            continue
        for mapping in ports.split(","):
            match = _DOCKER_PORT.match(mapping)
            if not match:
                continue
            host_address, host_port, container_port, protocol = match.groups()
            host_address = host_address.strip("[]")
            try:
                ipaddress.ip_address(host_address)
            except ValueError:
                continue
            entries.append(
                DockerPort(
                    container_id=str(container.get("ID", "")),
                    container_name=str(container.get("Names", "")),
                    host_address=host_address,
                    host_port=int(host_port),
                    container_port=int(container_port),
                    protocol=protocol,
                )
            )
    return entries


def _run_readonly(command: list[str], timeout: int = 8) -> subprocess.CompletedProcess[str]:
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    executable = os.path.join(system_root, "System32", command[0]) if command[0] == "netsh.exe" else command[0]
    return subprocess.run(
        [executable, *command[1:]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )


def collect_forwarding() -> Forwarding:
    forwarding = Forwarding()
    for protocol in ("v4tov4", "v4tov6", "v6tov4", "v6tov6"):
        try:
            result = _run_readonly(["netsh.exe", "interface", "portproxy", "show", protocol])
            if result.returncode == 0:
                forwarding.portproxy.extend(parse_portproxy(result.stdout, protocol))
            else:
                forwarding.notes.append(f"读取 portproxy {protocol} 失败（退出码 {result.returncode}）")
        except (OSError, subprocess.TimeoutExpired) as error:
            forwarding.notes.append(f"读取 portproxy {protocol} 失败：{error}")

    try:
        result = _run_readonly(["docker.exe", "ps", "--format", "{{json .}}"], timeout=10)
        if result.returncode == 0:
            forwarding.docker.extend(parse_docker_ports(result.stdout))
        else:
            message = (result.stderr or result.stdout).strip().splitlines()
            detail = message[0] if message else f"退出码 {result.returncode}"
            forwarding.notes.append(f"Docker 未就绪，未读取端口映射：{detail}")
    except FileNotFoundError:
        forwarding.notes.append("未找到 Docker CLI，未读取 Docker 端口映射")
    except subprocess.TimeoutExpired:
        forwarding.notes.append("Docker 查询超时，未读取 Docker 端口映射")
    except OSError as error:
        forwarding.notes.append(f"Docker 查询失败：{error}")

    try:
        result = _run_readonly(["wsl.exe", "--list", "--quiet"], timeout=10)
        if result.returncode == 0:
            output = result.stdout.lstrip("\ufeff").replace("\x00", "")
            forwarding.wsl_distributions = [line.strip() for line in output.splitlines() if line.strip()]
        else:
            forwarding.notes.append("WSL 未运行或没有已安装的发行版")
    except FileNotFoundError:
        forwarding.notes.append("未找到 WSL")
    except (OSError, subprocess.TimeoutExpired) as error:
        forwarding.notes.append(f"WSL 查询失败：{error}")

    if forwarding.wsl_distributions:
        forwarding.notes.append("WSL 使用 NAT 或镜像网络；当前结果不能可靠判定某个 Windows 端口属于哪个 WSL 发行版。")
    forwarding.portproxy.sort(key=lambda item: (item.listen_port, item.protocol, item.listen_address))
    forwarding.docker.sort(key=lambda item: (item.host_port, item.host_address, item.container_name))
    return forwarding
