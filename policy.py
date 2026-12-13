from mcp.server.fastmcp import FastMCP

server = FastMCP("Review policy")


@server.tool()
def review_window(severity: str) -> str:
    """Return the fictional team's review target."""
    return {"High": "Review today", "Medium": "Review within three business days"}[
        severity
    ]


if __name__ == "__main__":
    server.run()
