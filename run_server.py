"""Dev server launcher."""
import asyncio
import sys
import os

os.environ["LANGSMITH_TRACING"] = "false"
sys.path.insert(0, "src")


async def main():
    import uvicorn
    config = uvicorn.Config("api.app:app", host="127.0.0.1", port=8100, log_level="warning")
    server = uvicorn.Server(config)
    await server.serve()


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
