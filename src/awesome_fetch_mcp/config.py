import os
import ssl

# Model configuration
MCP_MODEL_PROVIDER = os.getenv("MCP_MODEL_PROVIDER")  # "bedrock"
MCP_MODEL_NAME = os.getenv("MCP_MODEL_NAME")  # e.g. "us.anthropic.claude-sonnet-4-20250514-v1:0"
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Feature flags based on provider/model presence (Bedrock uses IAM auth, no API key needed)
VISION_ENABLED = bool(MCP_MODEL_PROVIDER and MCP_MODEL_NAME)

# Security and Networking
ALLOW_UNSAFE_IPS = os.getenv("ALLOW_UNSAFE_IPS", "false").lower() == "true"

# Optional network proxies
HTTP_PROXY = os.getenv("HTTP_PROXY")
HTTPS_PROXY = os.getenv("HTTPS_PROXY")
NO_PROXY = os.getenv("NO_PROXY")

# Global limits
MAX_CHARS = 20000
MAX_PAYLOAD_SIZE = 50 * 1024 * 1024  # 50MB
MAX_IMAGE_DIM = 2048

# Transport
MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "streamable-http")
MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8000"))

# SSL: aiohttp is only used for binary file downloads (PDF, DOCX, etc.)
# Playwright handles HTML/HTTPS with its own SSL stack.
# Set AIOHTTP_SSL_VERIFY=false to disable SSL verification for aiohttp.
AIOHTTP_SSL_VERIFY = os.getenv("AIOHTTP_SSL_VERIFY", "true").lower() == "true"

# Authentication
AUTH_SECRET = os.getenv("AUTH_SECRET")  # None = 認証無効（開発モード）
TOKEN_EXPIRY_MINUTES = int(os.getenv("TOKEN_EXPIRY_MINUTES", "15"))

def create_ssl_context():
    """Create SSL context for aiohttp. Returns False to disable verification if configured."""
    if not AIOHTTP_SSL_VERIFY:
        return False
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except (ImportError, ssl.SSLError):
        return ssl.create_default_context()
