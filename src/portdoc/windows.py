import ctypes
from ctypes import wintypes
import os
import re
import subprocess
import socket
import struct

from .models import DockerPort, Forwarding, Listener, PortProxy


ERROR_INSUFFICIENT_BUFFER = 122
ERROR_SUCCESS = 0
AF_INET = 2
AF_INET6 = 23
TCP_TABLE_OWNER_PID_LISTENER = 3
UDP_TABLE_OWNER_PID = 1
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def decode_port(raw_port: int) -> int:
    return raw_port & 0xFFFF


def decode_ipv4(raw_address: int) -> str:
    return socket.inet_ntop(socket.AF_INET, struct.pack("!I", raw_address & 0xFFFFFFFF))


def decode_ipv6(raw_table: bytes, offset: int) -> str:
    raw = raw_table[offset : offset + 16]
    scope = struct.unpack_from("<I", raw_table, offset + 16)[0]
    suffix = f"%{scope}" if scope else ""
    return socket.inet_ntop(socket.AF_INET6, raw) + suffix


def decode_listeners(table: ctypes.Array[wintypes.BYTE], protocol: str, family: int) -> list[Listener]:
    raw_table = bytes(table)
    if family == AF_INET and protocol == "tcp":
        row_size, address_offset, port_offset, pid_offset = 24, 4, 8, 20
    elif family == AF_INET and protocol == "udp":
        row_size, address_offset, port_offset, pid_offset = 12, 4, 8, 8
    elif family == AF_INET6 and protocol == "tcp":
        row_size, address_offset, port_offset, pid_offset = 56, 0, 20, 52
    else:
        row_size, address_offset, port_offset, pid_offset = 28, 0, 16, 24

    count = struct.unpack_from("<I", raw_table, 0)[0]
    listeners = []
    for index in range(count):
        offset = 4 + index * row_size
        raw_port = struct.unpack_from("<I", raw_table, offset + port_offset)[0]
        pid = struct.unpack_from("<I", raw_table, offset + pid_offset)[0] or None
        if family == AF_INET:
            raw_address = struct.unpack_from("<I", raw_table, offset + address_offset)[0]
            address = decode_ipv4(raw_address)
        else:
            address = decode_ipv6(raw_table, offset + address_offset)
        listeners.append(Listener(protocol=protocol, address=address, port=decode_port(raw_port), pid=pid))
    return listeners


def get_process_image_path(pid: int | None) -> tuple[str | None, str | None, str | None]:
    if pid is None:
        return None, None, "进程已退出或系统未提供 PID"
    if pid == 0:
        return "System Idle Process", None, None
    if pid == 4:
        return "System", None, None

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        error = ctypes.get_last_error()
        reason = "权限不足" if error == 5 else f"无法打开进程（Windows 错误 {error}）"
        return None, None, reason
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            error = ctypes.get_last_error()
            return None, None, f"无法读取进程路径（Windows 错误 {error}）"
        path = buffer.value
        return path.rsplit("\\", 1)[-1], path, None
    finally:
        kernel32.CloseHandle(handle)


def _get_table(function_name: str, family: int, table_class: int) -> ctypes.Array[wintypes.BYTE]:
    iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)
    function = getattr(iphlpapi, function_name)
    function.argtypes = [
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
        wintypes.BOOL,
        wintypes.ULONG,
        wintypes.ULONG,
    ]
    function.restype = wintypes.DWORD
    size = wintypes.ULONG(0)
    result = function(family, None, False, table_class, 0)
    if result not in (ERROR_INSUFFICIENT_BUFFER, ERROR_SUCCESS):
        raise ctypes.WinError(result)
    buffer = ctypes.create_string_buffer(max(size.value, 4))
    result = function(family, ctypes.byref(size), False, table_class, 0)
    if result != ERROR_SUCCESS:
        raise ctypes.WinError(result)
    return buffer


_NETSTAT_ROW = re.compile(
    r"^\s*(TCP|UDP)\s+(\S+)\s+(\S+)\s+(LISTENING|\S+)\s+(\d+)\s*$",
    re.IGNORECASE,
)


def _split_endpoint(endpoint: str) -> tuple[str, int] | None:
    if endpoint.startswith("["):
        match = re.fullmatch(r"\[([^]]+)](?::(\d+))?", endpoint)
        if not match:
            return None
        address, port = match.groups()
    elif endpoint.count(":") == 1:
        address, port = endpoint.rsplit(":", 1)
    elif endpoint.count(":") > 1:
        address, port = endpoint.rsplit(":", 1)
        address = address.strip("[]")
    else:
        return None
    if not port or not 0 <= int(port) <= 65535:
        return None
    try:
        ipaddress_address = socket.inet_pton(socket.AF_INET6 if ":" in address else socket.AF_INET, address.split("%", 1)[0])
    except OSError:
        return None
    if not ipaddress_address:
        return None
    return address, int(port)


def _collect_with_netstat(protocol: str, family: int) -> list[Listener]:
    command = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "netstat.exe")
    result = subprocess.run(
        [command, "-ano", "-p", protocol],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )
    if result.returncode != 0:
        raise OSError(f"netstat 退出码 {result.returncode}")
    listeners = []
    for line in result.stdout.splitlines():
        match = _NETSTAT_ROW.match(line)
        if not match or match.group(1).upper() != protocol.upper():
            continue
        if protocol == "tcp" and match.group(4).upper() != "LISTENING":
            continue
        endpoint = _split_endpoint(match.group(2))
        if endpoint is None:
            continue
        address, port = endpoint
        is_ipv6 = ":" in address
        if is_ipv6 != (family == AF_INET6):
            continue
        pid = int(match.group(5))
        listeners.append(Listener(protocol, address, port, pid or None))
    return listeners


def collect_listeners() -> tuple[list[Listener], list[str]]:
    listeners = []
    warnings = []
    process_cache: dict[int, tuple[str | None, str | None, str | None]] = {}
    for protocol, family, function_name, table_class in (
        ("tcp", AF_INET, "GetExtendedTcpTable", TCP_TABLE_OWNER_PID_LISTENER),
        ("tcp", AF_INET6, "GetExtendedTcpTable", TCP_TABLE_OWNER_PID_LISTENER),
        ("udp", AF_INET, "GetExtendedUdpTable", UDP_TABLE_OWNER_PID),
        ("udp", AF_INET6, "GetExtendedUdpTable", UDP_TABLE_OWNER_PID),
    ):
        try:
            try:
                table = _get_table(function_name, family, table_class)
                listeners.extend(decode_listeners(table, protocol, family))
            except OSError as api_error:
                listeners.extend(_collect_with_netstat(protocol, family))
                warnings.append(
                    f"{protocol.upper()} {'IPv6' if family == AF_INET6 else 'IPv4'} 系统 API 不可用"
                    f"（Windows 错误 {getattr(api_error, 'winerror', '?')}），已使用只读 netstat 回退"
                )
        except OSError as error:
            warnings.append(f"读取 {protocol.upper()} {'IPv6' if family == AF_INET6 else 'IPv4'} 监听表失败：{error}")

    for listener in listeners:
        if listener.pid not in process_cache:
            process_cache[listener.pid] = get_process_image_path(listener.pid)
        listener.process, listener.path, listener.process_error = process_cache[listener.pid]
    listeners.sort(key=lambda item: (item.port, item.protocol, item.address, item.pid or 0))
    return listeners, warnings
