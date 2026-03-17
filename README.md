[English](README.md) | [日本語](README.ja.md) | [中文](README.zh.md)

# awesome-fetch-mcp

A secure, high-speed URL fetch MCP server for LLM agents.

---

## Why awesome-fetch-mcp

Giving LLM agents URL fetch capabilities introduces the following problems.

### 1. SSRF (Server-Side Request Forgery) Vulnerability

When an LLM agent directly fetches user-supplied URLs, it can enable unauthorized access to private networks (`127.0.0.1`, `10.x.x.x`, `169.254.169.254`, etc.). In cloud environments, there is a risk of credential leakage via IMDS (Instance Metadata Service).

awesome-fetch-mcp **deterministically** enforces URL scheme validation, private IP checks on DNS resolution results, and payload size limits, providing a security boundary that does not depend on LLM judgment.

### 2. Context Pollution and Window Destruction

When fetch results contain image binaries, large volumes of base64-encoded data overwhelm the LLM's context window. Returning tens of thousands of characters of raw document content can exceed and destroy the context window.

awesome-fetch-mcp converts content into structured Markdown text before returning it. Images are analyzed by a server-side LLM and converted to text, full-text retrieval is capped at 20,000 characters, and `outline` and `metadata` modes allow extracting only the information needed.

### 3. Lack of Governance in Multi-Tenant Environments

```
# BAD: AI can arbitrarily access other tenants' data
fetch_tool(client_id="123abc", image_path="bobs_image.png")
```

When tenant identifiers or file paths are passed to an LLM as parameters, privilege escalation via prompt injection cannot be structurally prevented.

awesome-fetch-mcp does not include tenant information in tool parameters. Tenant authentication is handled through deterministic API access control using short-lived tokens (JWT), separating the LLM's probabilistic behavior from security.

### Design Principles

```
LLM Agent ──(MCP)──▶ awesome-fetch-mcp ──(Playwright)──▶ Internet
                      This is the deterministic boundary
```

| Principle | Approach |
|---|---|
| SSRF Prevention | Scheme validation + DNS resolution IP check + private IP rejection |
| Context Protection | Markdown conversion + character limit + extraction mode selection |
| Binary Handling | Server-side LLM image analysis + PDF/Office text extraction |
| Tenant Isolation | JWT short-lived token authentication + deterministic access control |
| Performance | Parallel URL fetching + Playwright concurrent connection control |

---

## Quick Start

### Installation

```bash
uv sync
uv run playwright install chromium
```

### Launch

```bash
# Start as a remote MCP server (default: streamable-http, port 8000)
uv run awesome-fetch

# Start with a custom port
MCP_PORT=8888 uv run awesome-fetch

# Start in stdio mode
MCP_TRANSPORT=stdio uv run awesome-fetch
```

---

## Environment Variables

Environment variables are defined in `src/awesome_fetch_mcp/config.py`.

| Variable | Description | Default |
|---|---|---|
| `MCP_TRANSPORT` | Transport mode (`streamable-http`, `stdio`, `sse`) | `streamable-http` |
| `MCP_HOST` | Host to bind to | `0.0.0.0` |
| `MCP_PORT` | Port to listen on | `8000` |
| `MCP_MODEL_PROVIDER` | Model provider (`bedrock`). Enables image analysis when set together with `MCP_MODEL_NAME` | None |
| `MCP_MODEL_NAME` | Model name (e.g., `global.anthropic.claude-sonnet-4-6`) | None |
| `AWS_REGION` | AWS Bedrock region | `us-east-1` |
| `TOKEN_EXPIRY_MINUTES` | JWT token expiry period (minutes) | `15` |
| `ALLOW_UNSAFE_IPS` | Allow access to private IPs | `false` |
| `HTTP_PROXY` | HTTP proxy | None |
| `HTTPS_PROXY` | HTTPS proxy | None |
| `NO_PROXY` | Proxy exclusion list | None |
| `AIOHTTP_SSL_VERIFY` | SSL verification for aiohttp | `true` |
| `AUTH_SECRET` | Enables JWT token authentication when set. No authentication when unset (development mode) | None |

---

## Tool Reference

### awesome_fetch

A tool that fetches URLs and returns content as structured Markdown.

#### Parameters

| Parameter | Required | Default | Description |
|---|---|---|---|
| `urls` | Yes | - | List of URLs to fetch |
| `mode` | No | `"full"` | Extraction mode |
| `force` | No | `false` | Ignore character limit (20,000 characters) |
| `wait_for` | No | `0` | Wait time for dynamic content (milliseconds) |
| `headers` | No | None | Custom HTTP headers dictionary |
| `image_prompt` | No | None | Additional prompt for image analysis (e.g., `"Extract the insurance premium for a 35-year-old male from the table"`) |

#### Extraction Modes (`mode`)

| Mode | Description |
|---|---|
| `full` | Convert full text to Markdown and return |
| `outline` | Extract and return headings only (h1-h6) |
| `metadata` | Return only the title and description |

---

## Client Configuration

### Claude Desktop (`claude_desktop_config.json`)

**Connecting via remote MCP (streamable-http):**

```json
{
  "mcpServers": {
    "awesome-fetch": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

**Connecting via stdio mode:**

```json
{
  "mcpServers": {
    "awesome-fetch": {
      "command": "uv",
      "args": ["--directory", "/path/to/awesome-fetch-mcp", "run", "awesome-fetch"],
      "env": {
        "MCP_TRANSPORT": "stdio"
      }
    }
  }
}
```

### Cursor (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "awesome-fetch": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

### Claude Code

```bash
claude mcp add awesome-fetch http://localhost:8000/mcp
```

---

## Transport Modes

This server supports 3 transport modes.

| Mode | Use Case | Configuration |
|---|---|---|
| `streamable-http` | Operates as a remote MCP server. Supports simultaneous connections from multiple clients. Default mode. | `MCP_TRANSPORT=streamable-http` |
| `stdio` | Communicates via standard I/O. Used when launching the process directly from local clients such as Claude Desktop. | `MCP_TRANSPORT=stdio` |
| `sse` | Communicates via Server-Sent Events. Used when streaming support is required. | `MCP_TRANSPORT=sse` |

---

## Architecture

Requests are processed in the following 3 steps.

1. **Analyze** -- URL validation (scheme verification, private IP rejection via SSRF protection)
2. **Execute** -- Determine content type with Playwright; convert HTML to Markdown, download and extract text from binaries (PDF, etc.) via aiohttp, analyze images with a server-side LLM
3. **Review** -- Character limit check (in `full` mode with `force=false`, exceeding 20,000 characters returns an error)

### Supported Formats

| Format | Processing Method |
|---|---|
| HTML | Render with Playwright, convert to Markdown |
| PDF | Text extraction (PyMuPDF) |
| DOCX / XLSX / PPTX | Text extraction (python-docx / openpyxl / python-pptx) |
| Images | Server-side LLM analysis, return as text |

---

## Deploy Architecture

By deploying awesome-fetch-mcp as the network boundary for AI agents, you can achieve Defense in Depth.

**Core principle: Do not give AI agents direct internet access -- allow external URL access only through the SSRF-protected awesome-fetch.**

### Recommended Configuration: Private Subnet + NAT Gateway

```
                     Internet
                        │
                    [ IGW/NAT ]
                        │
               ┌─── private subnet ───┐
               │                      │
               │  ┌────────────────┐  │
               │  │ awesome-fetch  │──┼──▶ NAT GW (outbound only)
               │  │   MCP server   │  │
               │  └───▲────────────┘  │
               │      │ http (VPC内)  │
               │  ┌───┴────────────┐  │
               │  │  AI Agent App  │  │
               │  │  (EC2/ECS)     │  │
               │  └────────────────┘  │
               └──────────────────────┘
                SG: Internal traffic only
```

- Both awesome-fetch and AI Agent are deployed in a **Private Subnet**
- **NAT Gateway** provides outbound-only internet access (for URL fetching)
- Only NAT GW / ALB in the Public Subnet, minimizing the attack surface
- Security Group restricts access to `awesome-fetch:8000` to the AI Agent only

### Cost-Optimized Configuration: Public Subnet (No NAT GW)

To avoid NAT Gateway costs (fixed fees + data transfer charges), awesome-fetch can be deployed in a Public Subnet.

```
               private subnet
               ┌────────────────────┐
               │  AI Agent App      │
               │  (EC2/ECS)         │
               └───┬────────────────┘
                   │ http (VPC内)
               public subnet
               ┌───▼────────────────┐
               │  awesome-fetch     │
               │  MCP server        │
               │───────IGW──────────│
               └────────────────────┘
```

- AI Agent is deployed in a **Private Subnet** (no direct internet access)
- awesome-fetch is deployed in a **Public Subnet**, fetching URLs via IGW
- **Restrict awesome-fetch inbound traffic via Security Group to only the AI Agent's SG** (deny direct access to the public IP)

### Defense in Depth Benefits

| Layer | Defense |
|---------|------|
| **Network** | AI Agent has no direct internet access. URL fetching only through awesome-fetch |
| **Application** | SSRF protection (private IP rejection, scheme validation, payload size limits) |
| **Authentication** | Tenant isolation via JWT short-lived tokens |
| **Data** | Context window protection (character limits + image-to-text conversion) |

Even if a bypass is discovered in the application-layer SSRF protection, the network layer blocks the AI Agent's direct internet access, preventing agent-originated SSRF attacks.
