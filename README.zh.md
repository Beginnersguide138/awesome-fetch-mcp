[English](README.md) | [日本語](README.ja.md) | [中文](README.zh.md)

# awesome-fetch-mcp

为 LLM 代理打造的安全、高速 URL 抓取 MCP 服务器。

---

## 为什么选择 awesome-fetch-mcp

当 LLM 代理具备 URL 抓取能力时，会产生以下问题。

### 1. SSRF（服务端请求伪造）隐患

当 LLM 代理直接抓取用户输入的 URL 时，可能导致对私有网络（`127.0.0.1`、`10.x.x.x`、`169.254.169.254` 等）的未授权访问。在云环境中，存在通过 IMDS（实例元数据服务）泄露凭证的风险。

awesome-fetch-mcp **确定性地**执行 URL 协议验证、DNS 解析结果的私有 IP 检查和载荷大小限制，提供不依赖 LLM 判断的安全边界。

### 2. 上下文污染与窗口破坏

当抓取结果为图像二进制数据时，大量 base64 编码数据会挤占 LLM 的上下文窗口。如果直接返回数万字符的文档，将导致上下文窗口溢出或崩溃。

awesome-fetch-mcp 将内容转换为结构化的 Markdown 文本返回。图像由服务端 LLM 分析并转为文本，全文抓取设有 20,000 字符限制，还可通过 `outline` 和 `metadata` 模式仅提取所需信息。

### 3. 多租户环境中的治理缺失

```
# BAD: AI 可能随意访问其他租户的数据
fetch_tool(client_id="123abc", image_path="bobs_image.png")
```

如果将租户标识符或文件路径作为参数传递给 LLM，则无法从结构上防止通过提示注入实现的权限提升。

awesome-fetch-mcp 不在工具参数中包含租户信息。租户认证通过短时效令牌（JWT）进行确定性的 API 访问控制，将 LLM 的概率性行为与安全性分离。

### 设计原则

```
LLM 代理 ──(MCP)──▶ awesome-fetch-mcp ──(Playwright)──▶ 互联网
                     此处为确定性边界
```

| 原则 | 手段 |
|---|---|
| SSRF 防护 | 协议验证 + DNS 解析目标 IP 检查 + 私有 IP 拒绝 |
| 上下文保护 | Markdown 转换 + 字符数限制 + 提取模式选择 |
| 二进制处理 | 服务端 LLM 图像分析 + PDF/Office 文本提取 |
| 租户隔离 | JWT 短时效令牌认证 + 确定性访问控制 |
| 高速化 | URL 并行抓取 + Playwright 并发连接控制 |

---

## 快速开始

### 安装

```bash
uv sync
uv run playwright install chromium
```

### 启动

```bash
# 作为远程 MCP 服务器启动（默认：streamable-http，端口 8000）
uv run awesome-fetch

# 使用自定义端口启动
MCP_PORT=8888 uv run awesome-fetch

# 以 stdio 模式启动
MCP_TRANSPORT=stdio uv run awesome-fetch
```

---

## 环境变量

环境变量在 `src/awesome_fetch_mcp/config.py` 中定义。

| 变量名 | 说明 | 默认值 |
|---|---|---|
| `MCP_TRANSPORT` | 传输模式 (`streamable-http`, `stdio`, `sse`) | `streamable-http` |
| `MCP_HOST` | 绑定的主机地址 | `0.0.0.0` |
| `MCP_PORT` | 监听端口 | `8000` |
| `MCP_MODEL_PROVIDER` | 模型提供商（`bedrock`）。与 `MCP_MODEL_NAME` 一起设置时启用图像分析 | 无 |
| `MCP_MODEL_NAME` | 模型名称（例：`global.anthropic.claude-sonnet-4-6`） | 无 |
| `AWS_REGION` | AWS Bedrock 区域 | `us-east-1` |
| `TOKEN_EXPIRY_MINUTES` | JWT 令牌有效期（分钟） | `15` |
| `ALLOW_UNSAFE_IPS` | 允许访问私有 IP | `false` |
| `HTTP_PROXY` | HTTP 代理 | 无 |
| `HTTPS_PROXY` | HTTPS 代理 | 无 |
| `NO_PROXY` | 代理排除列表 | 无 |
| `AIOHTTP_SSL_VERIFY` | aiohttp 的 SSL 验证 | `true` |
| `AUTH_SECRET` | 设置后启用 JWT 令牌认证。未设置时无认证（开发模式） | 无 |

---

## 工具参考

### awesome_fetch

抓取 URL 并将内容以结构化 Markdown 形式返回的工具。

#### 参数

| 参数 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `urls` | 是 | - | 要抓取的 URL 列表 |
| `mode` | 否 | `"full"` | 提取模式 |
| `force` | 否 | `false` | 忽略字符数限制（20,000 字符） |
| `wait_for` | 否 | `0` | 等待动态内容的时间（毫秒） |
| `headers` | 否 | 无 | 自定义 HTTP 请求头字典 |
| `image_prompt` | 否 | 无 | 图像分析时的附加提示（例：`"从表格中提取35岁男性的保险费"`） |

#### 提取模式 (`mode`)

| 模式 | 说明 |
|---|---|
| `full` | 将全文转换为 Markdown 返回 |
| `outline` | 仅提取标题（h1-h6）返回 |
| `metadata` | 仅返回标题和 description |

---

## 客户端配置

### Claude Desktop (`claude_desktop_config.json`)

**通过远程 MCP（streamable-http）连接：**

```json
{
  "mcpServers": {
    "awesome-fetch": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

**通过 stdio 模式连接：**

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

## 传输模式

本服务器支持 3 种传输模式。

| 模式 | 用途 | 配置值 |
|---|---|---|
| `streamable-http` | 作为远程 MCP 服务器运行。支持多客户端同时连接。默认模式。 | `MCP_TRANSPORT=streamable-http` |
| `stdio` | 通过标准输入输出通信。用于从 Claude Desktop 等本地客户端直接启动进程。 | `MCP_TRANSPORT=stdio` |
| `sse` | 通过 Server-Sent Events 通信。用于需要流式传输支持的场景。 | `MCP_TRANSPORT=sse` |

---

## 架构

请求通过以下 3 个步骤处理。

1. **Analyze** -- URL 验证（协议验证、SSRF 防护的私有 IP 拒绝）
2. **Execute** -- 通过 Playwright 判定内容类型，HTML 转换为 Markdown，二进制文件（PDF 等）通过 aiohttp 下载并提取文本，图像由服务端 LLM 分析
3. **Review** -- 字符数限制检查（`full` 模式下，`force=false` 时超过 20,000 字符将报错）

### 支持的格式

| 格式 | 处理方式 |
|---|---|
| HTML | 通过 Playwright 渲染后转换为 Markdown |
| PDF | 文本提取（PyMuPDF） |
| DOCX / XLSX / PPTX | 文本提取（python-docx / openpyxl / python-pptx） |
| 图像 | 服务端 LLM 分析后返回文本 |

---

## 部署架构

将 awesome-fetch-mcp 部署为 AI 代理的网络边界，可实现纵深防御（Defense in Depth）。

**核心理念：不给 AI 代理直接的互联网访问权限，仅允许通过具有 SSRF 防护的 awesome-fetch 访问外部 URL。**

### 推荐配置：Private Subnet + NAT Gateway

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
                SG: 仅允许内部通信
```

- awesome-fetch 和 AI Agent 均部署在 **Private Subnet** 中
- 通过 **NAT Gateway** 实现仅出站的互联网访问（用于 URL 抓取）
- Public Subnet 中仅部署 NAT GW / ALB，攻击面最小化
- 通过 Security Group 限制 `awesome-fetch:8000` 仅允许来自 AI Agent 的访问

### 成本优化配置：Public Subnet（省略 NAT GW）

如需避免 NAT Gateway 的成本（固定费用 + 数据传输费），可将 awesome-fetch 部署在 Public Subnet 中。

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

- AI Agent 部署在 **Private Subnet** 中（无直接互联网访问）
- awesome-fetch 部署在 **Public Subnet** 中，通过 IGW 抓取 URL
- **必须通过 Security Group 限制 awesome-fetch 的入站流量仅允许来自 AI Agent 的 SG**（拒绝对公网 IP 的直接访问）

### 纵深防御效果

| 层级 | 防御措施 |
|---------|------|
| **Network** | AI Agent 无直接互联网访问。URL 抓取仅通过 awesome-fetch |
| **Application** | SSRF 防护（私有 IP 拒绝、协议验证、载荷大小限制） |
| **Authentication** | 通过 JWT 短时效令牌实现租户隔离 |
| **Data** | 上下文窗口保护（字符数限制 + 图像文本转换） |

即使应用层的 SSRF 防护被发现绕过方式，由于网络层已阻断 AI Agent 的直接互联网访问，因此以代理为起点的 SSRF 攻击无法成立。
