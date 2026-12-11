# freebie-radar-mcp

An [MCP](https://modelcontextprotocol.io/) server that wraps the public, read-only API of [Resource Radar](https://radar.zichuanlan.top/) (freebie-radar), so AI agents can search and browse curated deals and freebies — free AI credits, game giveaways, software licenses, VPS offers and more — collected from LINUX DO, NodeSeek, NodeLoc, Telegram channels, Steam/Epic freebies and other sources.

No account, no API key, no scraping: the site's JSON API is public and unauthenticated, and this server only reads it.

## Tools

| Tool | What it does |
|---|---|
| `list_deals` | Recent deals, mirroring the site's front page (curated "verified" preset, newest first). Filter by `days`, `category` (e.g. `ai`, `game`, `vps`), `kind`, `min_score`, `sort`, `preset`. |
| `search_deals` | Keyword search across the whole radar. Add `preset="verified"` or `min_score` to cut low-quality noise. |
| `list_categories` | All categories and kinds with live item counts. |
| `list_sources` | Collection sources (id, display name, item count). |
| `daily_digest` | The site's editor-picked daily digest, with full item details. |

Every item comes back trimmed to what an agent needs: title, source, category, kind, how to claim it (`free` / `conditional` / ...), price, quality score, tags, redemption codes, expiry, timestamps, the original post URL, a short summary, and the site's AI keep-reason.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py        # stdio MCP server
```

Smoke test (spawns the server and calls its tools for real):

```bash
.venv/bin/python test_client.py
```

## MCP client configuration

```json
{
  "mcpServers": {
    "freebie-radar": {
      "command": "/path/to/freebie-radar-mcp/.venv/bin/python",
      "args": ["/path/to/freebie-radar-mcp/server.py"]
    }
  }
}
```

## Configuration

| Env var | Purpose |
|---|---|
| `RADAR_BASE_URL` | Override the site address (default `https://radar.zichuanlan.top`). |
| `HTTPS_PROXY` / `HTTP_PROXY` | Proxy URL, if you reach the internet through one. Read from the environment, never hardcoded. |
| `RADAR_CA_BUNDLE` / `SSL_CERT_FILE` | CA bundle path, for TLS-intercepting proxies whose CA is in the system bundle but not in certifi's. |

## Notes

- Upstream project: [ZiChuanLan/freebie-radar](https://github.com/ZiChuanLan/freebie-radar). This server is an unofficial client of its public demo site's API; the API has no versioning promise, so if the site changes shape, `test_client.py` is the fastest way to spot it.
- Keep request volume close to ordinary browsing. The server paginates politely (100 items per page) and caches source names per process.
- Requires Python 3.12+. Dependencies are pinned (`mcp==1.30.0`, `httpx==0.29.0`); note `mcp` must stay `<2` for now, as 2.x renamed `FastMCP`.

## 中文说明

把[资源雷达](https://radar.zichuanlan.top/)（freebie-radar）的公开只读接口包成一个本地 MCP server（stdio），供 AI 助手调用：查最近的羊毛、按关键词搜免费 AI 额度/游戏喜加一/软件限免、看每日精选日报。全程只读公开数据，不登录任何账号，不带任何凭据。

工具：`list_deals`（最近优惠，可按分类/类型/评分筛）、`search_deals`（关键词搜全站）、`list_categories`、`list_sources`、`daily_digest`（每日精选）。安装和配置见上文 Quick start。

## License

MIT
