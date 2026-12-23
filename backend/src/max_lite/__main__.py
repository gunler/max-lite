"""max-lite starta | kod | version | prova-sandlada"""

import argparse
import asyncio
import sys

from max_lite import __version__, config, db, pairing, sandbox


def main() -> None:
    parser = argparse.ArgumentParser(prog="max-lite", description="MAX Lite på Jetson.")
    commands = ("starta", "kod", "version", "prova-sandlada")
    parser.add_argument("command", choices=commands, help="vad som ska göras")
    command = parser.parse_args().command
    if command == "version":
        print(__version__)
    elif command == "kod":
        db.init()
        print(f"Engångskod: {pairing.new_code()}")
        print(f"Den gäller i {pairing.CODE_AGE_S // 60} minuter och för en enhet.")
    elif command == "prova-sandlada":
        try:
            problems = asyncio.run(sandbox.check())
        except sandbox.Unavailable as err:
            problems = [str(err)]
        print("\n".join(problems) or "Sandlådan håller tätt.")
        sys.exit(bool(problems))
    else:
        import uvicorn

        uvicorn.run(
            "max_lite.app:app",
            host=config.HOST,
            port=config.PORT,
            log_level="info",
            access_log=False,
            timeout_graceful_shutdown=3,
        )


if __name__ == "__main__":
    main()
