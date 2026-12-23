"""max-lite starta | kod | version | prova-sandlada, or kopia | prova-kopia | aterstall PATH"""

import argparse
import asyncio
import sys
from pathlib import Path

from max_lite import __version__, backup, config, db, pairing, sandbox


def main() -> None:
    parser = argparse.ArgumentParser(prog="max-lite", description="MAX Lite på Jetson.")
    with_path = ("kopia", "prova-kopia", "aterstall")
    commands = ("starta", "kod", "version", "prova-sandlada", *with_path)
    parser.add_argument("command", choices=commands, help="vad som ska göras")
    parser.add_argument("path", nargs="?", type=Path, help="mappen eller filen för en kopia")
    args = parser.parse_args()
    command = args.command
    if (command in with_path) != (args.path is not None):
        parser.error("kopia, prova-kopia och aterstall ska ha en mapp eller fil, de andra inte")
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
    elif command in with_path:
        try:
            _backup(command, args.path)
        except backup.Problem as err:
            sys.exit(str(err))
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


def _backup(command: str, path: Path) -> None:
    if command == "kopia":
        file, missing = backup.save(path)
        print(f"Kopian är klar: {file} ({file.stat().st_size / 1e6:.1f} MB)")
        if missing:
            print(f"OBS: {missing} dokument eller bilder saknades på disken och är inte med.")
    elif command == "prova-kopia":
        print(backup.check(path))
    else:
        old = backup.restore(path)
        print("Återställt.")
        if old:
            print(f"Det du hade innan ligger kvar i {old}")


if __name__ == "__main__":
    main()
