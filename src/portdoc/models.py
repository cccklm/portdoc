from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Listener:
    protocol: str
    address: str
    port: int
    pid: int | None
    process: str | None = None
    path: str | None = None
    process_error: str | None = None


@dataclass
class PortProxy:
    protocol: str
    listen_address: str
    listen_port: int
    connect_address: str
    connect_port: int


@dataclass
class DockerPort:
    container_id: str
    container_name: str
    host_address: str
    host_port: int
    container_port: int
    protocol: str


@dataclass
class Forwarding:
    portproxy: list[PortProxy] = field(default_factory=list)
    docker: list[DockerPort] = field(default_factory=list)
    wsl_distributions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class Report:
    generated_at: str
    hostname: str
    version: str
    listeners: list[Listener]
    requested_ports: list[int]
    forwarding: Forwarding
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
