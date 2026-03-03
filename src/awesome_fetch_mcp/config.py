import os

# Model configuration
MCP_MODEL_PROVIDER = os.getenv("MCP_MODEL_PROVIDER")
MCP_MODEL_NAME = os.getenv("MCP_MODEL_NAME")
MODEL_API_KEY = os.getenv("MODEL_API_KEY")

# Feature flags based on API Key presence
VISION_ENABLED = bool(MODEL_API_KEY)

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
