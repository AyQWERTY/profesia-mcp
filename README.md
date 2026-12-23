# profesia-mcp

Search jobs on Profesia, a Slovak job board.

This MCP server connects your MCP client to [Profesia](https://www.profesia.sk).

## Tools

- `search_jobs`: search offers by keyword, place and distance, minimum salary, and work on site, from home or both. Each result has the employer, the salary, the age of the offer and a link.
- `read_job`: read one offer in full, with its description, its requirements and the information about the company.
- `suggest_location`: find the exact town, district or region when a place name is ambiguous.

The [tool reference](https://ayqwerty.github.io/profesia-mcp/) lists every parameter, with its allowed values and limits.

## Install

You need [uv](https://docs.astral.sh/uv/) and [Git](https://git-scm.com/). Add the server to your MCP client configuration:

```json
{
  "mcpServers": {
    "profesia": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/AyQWERTY/profesia-mcp", "profesia-mcp"]
    }
  }
}
```

The format of this file can differ between MCP clients. In Zed, the key is `context_servers` instead of `mcpServers`.

To update, restart the server in your client.

## Limits

- Profesia shows at most 500 result pages for one search. To reach other offers, narrow the filters.
- The salary filter keeps every offer that can reach your minimum, so the lower end of a salary range can be below it.
- The server does not translate. Offer texts are in the language of the offer, and salaries and dates in search results are usually in Slovak.
- The server depends on how the Profesia website works, so a change there can break it.

This project is not affiliated with Profesia.
