[English](README.md) | [日本語](README.ja.md) | [中文](README.zh.md)

# awesome-fetch-mcp

LLM エージェントのための、セキュアで高速な URL フェッチ MCP サーバー。

---

## Why awesome-fetch-mcp

LLM エージェントに URL フェッチ機能を持たせると、以下の問題が発生します。

### 1. SSRF（Server-Side Request Forgery）の温床

LLM エージェントがユーザー入力の URL をそのままフェッチすると、プライベートネットワーク（`127.0.0.1`, `10.x.x.x`, `169.254.169.254` 等）への不正アクセスが可能になります。クラウド環境では IMDS（Instance Metadata Service）経由でクレデンシャルが漏洩するリスクがあります。

awesome-fetch-mcp は、URL のスキーム検証、DNS 解決結果のプライベート IP チェック、ペイロードサイズ制限を**決定論的に**適用し、LLM の判断に依存しないセキュリティ境界を提供します。

### 2. コンテクスト汚染とウィンドウ破壊

フェッチ結果が画像バイナリの場合、base64 エンコードされた大量のデータが LLM のコンテクストウィンドウを圧迫します。数万文字のドキュメントをそのまま返せば、コンテクストウィンドウを超過・破壊します。

awesome-fetch-mcp は、コンテンツを構造化された Markdown テキストに変換して返却します。画像はサーバー側の LLM で解析しテキスト化、全文取得には 20,000 文字の制限を設け、`outline` や `metadata` モードで必要な情報だけを抽出できます。

### 3. マルチテナント環境でのガバナンス欠如

```
# BAD: AI の気まぐれで他テナントのデータにアクセス可能
fetch_tool(client_id="123abc", image_path="bobs_image.png")
```

LLM にテナント識別子やファイルパスをパラメータとして渡す設計では、プロンプトインジェクションによる権限昇格が構造的に防げません。

awesome-fetch-mcp は、ツールパラメータにテナント情報を含めません。テナント認証は短時間トークン（JWT）による決定論的な API アクセス制御で行い、LLM の確率的な振る舞いとセキュリティを分離します。

### 設計原則

```
LLM エージェント ──(MCP)──▶ awesome-fetch-mcp ──(Playwright)──▶ インターネット
                            ここが決定論的境界
```

| 原則 | 手段 |
|---|---|
| SSRF 防止 | スキーム検証 + DNS 解決先 IP チェック + プライベート IP 拒否 |
| コンテクスト保護 | Markdown 変換 + 文字数制限 + 抽出モード選択 |
| バイナリ処理 | サーバー側 LLM による画像解析 + PDF/Office テキスト抽出 |
| テナント分離 | JWT 短時間トークン認証 + 決定論的アクセス制御 |
| 高速化 | URL 並列フェッチ + Playwright 同時接続制御 |

---

## Quick Start

### インストール

```bash
uv sync
uv run playwright install chromium
```

### 起動

```bash
# Remote MCP サーバーとして起動（デフォルト: streamable-http, ポート 8000）
uv run awesome-fetch

# カスタムポートで起動
MCP_PORT=8888 uv run awesome-fetch

# stdio モードで起動
MCP_TRANSPORT=stdio uv run awesome-fetch
```

---

## Environment Variables

環境変数は `src/awesome_fetch_mcp/config.py` で定義されています。

| 変数名 | 説明 | デフォルト |
|---|---|---|
| `MCP_TRANSPORT` | トランスポートモード (`streamable-http`, `stdio`, `sse`) | `streamable-http` |
| `MCP_HOST` | バインドするホスト | `0.0.0.0` |
| `MCP_PORT` | リッスンするポート | `8000` |
| `MCP_MODEL_PROVIDER` | モデルプロバイダー（`bedrock`）。`MCP_MODEL_NAME` と共に設定すると画像解析が有効 | なし |
| `MCP_MODEL_NAME` | モデル名（例: `global.anthropic.claude-sonnet-4-6`） | なし |
| `AWS_REGION` | AWS Bedrock のリージョン | `us-east-1` |
| `TOKEN_EXPIRY_MINUTES` | JWT トークンの有効期間（分） | `15` |
| `ALLOW_UNSAFE_IPS` | プライベート IP へのアクセスを許可 | `false` |
| `HTTP_PROXY` | HTTP プロキシ | なし |
| `HTTPS_PROXY` | HTTPS プロキシ | なし |
| `NO_PROXY` | プロキシ除外リスト | なし |
| `AIOHTTP_SSL_VERIFY` | aiohttp の SSL 検証 | `true` |
| `AUTH_SECRET` | 設定すると JWT トークン認証が有効化。未設定で認証なし（開発モード） | なし |

---

## Tool Reference

### awesome_fetch

URL をフェッチし、コンテンツを構造化された Markdown として返すツールです。

#### パラメータ

| パラメータ | 必須 | デフォルト | 説明 |
|---|---|---|---|
| `urls` | はい | - | フェッチする URL のリスト |
| `mode` | いいえ | `"full"` | 抽出モード |
| `force` | いいえ | `false` | 文字数制限（20,000 文字）を無視する |
| `wait_for` | いいえ | `0` | 動的コンテンツの待機時間（ミリ秒） |
| `headers` | いいえ | なし | カスタム HTTP ヘッダー辞書 |
| `image_prompt` | いいえ | なし | 画像解析時の追加プロンプト（例: `"表から35歳男性の保険料を抽出"`） |

#### 抽出モード (`mode`)

| モード | 説明 |
|---|---|
| `full` | 全文を Markdown に変換して返す |
| `outline` | 見出し（h1〜h6）のみを抽出して返す |
| `metadata` | タイトルと description のみを返す |

---

## Client Configuration

### Claude Desktop (`claude_desktop_config.json`)

**Remote MCP（streamable-http）で接続する場合:**

```json
{
  "mcpServers": {
    "awesome-fetch": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

**stdio モードで接続する場合:**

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

本サーバーは 3 つのトランスポートモードをサポートしています。

| モード | 用途 | 設定値 |
|---|---|---|
| `streamable-http` | リモート MCP サーバーとして動作。複数クライアントからの同時接続に対応。デフォルトのモード。 | `MCP_TRANSPORT=streamable-http` |
| `stdio` | 標準入出力で通信。Claude Desktop などのローカルクライアントから直接プロセスを起動する場合に使用。 | `MCP_TRANSPORT=stdio` |
| `sse` | Server-Sent Events による通信。ストリーミング対応が必要な場合に使用。 | `MCP_TRANSPORT=sse` |

---

## Architecture

リクエストは以下の 3 ステップで処理されます。

1. **Analyze** -- URL バリデーション（スキーム検証、SSRF 保護によるプライベート IP 拒否）
2. **Execute** -- Playwright でコンテンツタイプを判定し、HTML は Markdown 変換、バイナリ（PDF 等）は aiohttp でダウンロード・テキスト抽出、画像はサーバー側 LLM で解析
3. **Review** -- 文字数制限チェック（`full` モード時、`force=false` で 20,000 文字超過はエラー）

### 対応フォーマット

| フォーマット | 処理方法 |
|---|---|
| HTML | Playwright でレンダリング → Markdown 変換 |
| PDF | テキスト抽出（PyMuPDF） |
| DOCX / XLSX / PPTX | テキスト抽出（python-docx / openpyxl / python-pptx） |
| 画像 | サーバー側 LLM で解析 → テキスト返却 |

---

## Deploy Architecture

awesome-fetch-mcp を AI エージェントのネットワーク境界として配置することで、多層防御（Defense in Depth）を実現できます。

**核心: AI エージェントに直接のインターネットアクセスを与えず、SSRF 保護済みの awesome-fetch 経由でのみ外部 URL にアクセスさせる。**

### 推奨構成: Private Subnet + NAT Gateway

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
                SG: 内部通信のみ許可
```

- awesome-fetch、AI Agent ともに **Private Subnet** に配置
- **NAT Gateway** で outbound-only のインターネットアクセス（URL 取得用）
- Public Subnet には NAT GW / ALB のみ。攻撃対象面が最小
- Security Group で `awesome-fetch:8000` へのアクセスを AI Agent からのみに制限

### コスト最適化構成: Public Subnet（NAT GW 省略）

NAT Gateway のコスト（固定費 + データ転送費）を回避する場合、awesome-fetch を Public Subnet に配置できます。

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

- AI Agent は **Private Subnet** に配置（直接のインターネットアクセスなし）
- awesome-fetch は **Public Subnet** に配置し、IGW 経由で URL を取得
- **Security Group で awesome-fetch の inbound を AI Agent の SG からのみに制限**すること（パブリック IP への直接アクセスを拒否）

### 多層防御の効果

| レイヤー | 防御 |
|---------|------|
| **Network** | AI Agent に直接のインターネットアクセスなし。URL フェッチは awesome-fetch 経由のみ |
| **Application** | SSRF 保護（プライベート IP 拒否、スキーム検証、ペイロードサイズ制限） |
| **Authentication** | JWT 短時間トークンによるテナント分離 |
| **Data** | コンテクストウィンドウ保護（文字数制限 + 画像テキスト変換） |

アプリケーション層の SSRF 保護にバイパスが発見された場合でも、ネットワーク層で AI Agent の直接インターネットアクセスを遮断しているため、エージェント起点の SSRF は成立しません。
