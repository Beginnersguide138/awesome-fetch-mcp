import logging
import boto3
from .config import MCP_MODEL_PROVIDER, MCP_MODEL_NAME, AWS_REGION

logger = logging.getLogger(__name__)

DEFAULT_IMAGE_PROMPT = "この画像の内容を詳細に説明してください。テキスト、表、グラフなどが含まれている場合は、その内容を正確に書き起こしてください。"

async def analyze_image(image_bytes: bytes, mime_type: str = "image/png", prompt: str | None = None) -> str:
    """Analyze an image using the configured LLM provider and return text description."""
    if MCP_MODEL_PROVIDER != "bedrock":
        return "[Image: LLM provider not configured]"

    image_prompt = prompt or DEFAULT_IMAGE_PROMPT

    try:
        import asyncio
        # boto3 is sync, run in executor
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, _bedrock_analyze, image_bytes, mime_type, image_prompt)
        return result
    except Exception as e:
        logger.error(f"Image analysis failed: {e}")
        return f"[Image analysis error: {e}]"


def _bedrock_analyze(image_bytes: bytes, mime_type: str, prompt: str) -> str:
    """Synchronous Bedrock converse API call."""
    client = boto3.client("bedrock-runtime", region_name=AWS_REGION)

    # Map MIME type to Bedrock format
    format_map = {
        "image/png": "png",
        "image/jpeg": "jpeg",
        "image/gif": "gif",
        "image/webp": "webp",
    }
    img_format = format_map.get(mime_type, "png")

    response = client.converse(
        modelId=MCP_MODEL_NAME,
        messages=[{
            "role": "user",
            "content": [
                {
                    "image": {
                        "format": img_format,
                        "source": {"bytes": image_bytes}
                    }
                },
                {
                    "text": prompt
                }
            ]
        }],
        inferenceConfig={
            "maxTokens": 4096,
        }
    )

    return response["output"]["message"]["content"][0]["text"]
