import ipaddress
import urllib.parse
import socket
import logging
from .config import ALLOW_UNSAFE_IPS, MAX_PAYLOAD_SIZE

logger = logging.getLogger(__name__)

def is_private_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return False

def get_ips_for_host(hostname: str) -> list[str]:
    try:
        # Resolve hostname to IP addresses
        addr_info = socket.getaddrinfo(hostname, None)
        return [info[4][0] for info in addr_info]
    except socket.gaierror:
        return []

def validate_url(url: str) -> bool:
    """
    Validates the URL.
    Returns True if valid, raises ValueError if invalid.
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Invalid URL scheme: {parsed.scheme}. Only http and https are allowed.")

    if not ALLOW_UNSAFE_IPS:
        hostname = parsed.hostname
        if not hostname:
            raise ValueError("Invalid URL: Missing hostname.")

        # Check if hostname itself is a private IP string
        if is_private_ip(hostname):
            raise ValueError(f"Access to private IP ({hostname}) is not allowed.")

        # Resolve hostname and check IPs
        ips = get_ips_for_host(hostname)
        for ip in ips:
            if is_private_ip(ip):
                raise ValueError(f"Resolved IP {ip} for host {hostname} is a private IP. Access denied.")

    return True

async def check_payload_size(session, url: str) -> int:
    """
    Checks the Content-Length header using a HEAD request.
    Raises ValueError if size exceeds MAX_PAYLOAD_SIZE.
    Returns the content length if available, otherwise 0.
    """
    try:
        async with session.head(url, allow_redirects=True) as response:
            content_length = response.headers.get('Content-Length')
            if content_length:
                size = int(content_length)
                if size > MAX_PAYLOAD_SIZE:
                    raise ValueError(f"Payload size ({size} bytes) exceeds maximum allowed size ({MAX_PAYLOAD_SIZE} bytes).")
                return size
    except ValueError:
        raise
    except Exception as e:
        logger.warning(f"Could not check payload size for {url}: {e}")
    return 0
