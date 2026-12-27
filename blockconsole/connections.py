"""Local connection addresses for the desktop interface."""
import ipaddress
from pathlib import Path
import socket


def server_port(folder: str) -> int:
    velocity = Path(folder) / "velocity.toml"
    if velocity.is_file():
        try:
            for line in velocity.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                if line.lstrip().startswith("bind"):
                    _, _, value = line.partition("=")
                    port = int(value.strip().strip("'\"").rsplit(":", 1)[1])
                    return port if 1 <= port <= 65535 else 25577
        except (OSError, ValueError, IndexError):
            return 25577
    try:
        lines = (Path(folder) / "server.properties").read_text(encoding="utf-8-sig", errors="replace").splitlines()
        for line in lines:
            key, separator, value = line.partition("=")
            if separator and key.strip() == "server-port":
                port = int(value.strip())
                return port if 1 <= port <= 65535 else 25565
    except (OSError, ValueError):
        pass
    return 25565


def local_addresses() -> list[str]:
    try:
        records = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []
    addresses = set()
    for record in records:
        try:
            address = ipaddress.IPv4Address(record[4][0])
        except ipaddress.AddressValueError:
            continue
        if not (address.is_loopback or address.is_link_local or address.is_unspecified):
            addresses.add(address)
    return [str(a) for a in sorted(addresses, key=lambda a: (not a.is_private, int(a)))]


def join_address(host: str, port: int) -> str:
    return host if port == 25565 else f"{host}:{port}"

