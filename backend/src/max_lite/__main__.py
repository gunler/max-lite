"""max-lite starta | kod | version | prova-sandlada, or kopia | prova-kopia | aterstall PATH,
or las [PATH] | byt-las | till-dator PATH for the stick: see vault.py"""

import argparse
import asyncio
import sys
from pathlib import Path

from max_lite import __version__, backup, config, db, pairing, sandbox, vault


def main() -> None:
    parser = argparse.ArgumentParser(prog="max-lite", description="MAX Lite på Jetson.")
    with_path = ("kopia", "prova-kopia", "aterstall", "till-dator")
    commands = ("starta", "kod", "version", "prova-sandlada", *with_path, "las", "byt-las")
    parser.add_argument("command", choices=commands, help="vad som ska göras")
    parser.add_argument("path", nargs="?", type=Path, help="mappen eller filen för en kopia")
    args = parser.parse_args()
    command = args.command
    if command != "las" and (command in with_path) != (args.path is not None):
        parser.error(f"{', '.join(with_path)} ska ha en mapp eller fil, de andra inte")
    if command == "version":
        print(__version__)
    elif command in ("las", "byt-las"):
        _password(command, args.path)
    elif command == "kod":
        _unlock()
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
    elif command == "till-dator":
        try:
            vault.recover()
            vault.take_key()
            vault.copy_out(args.path)
        except (vault.Problem, OSError, EOFError, KeyboardInterrupt) as err:
            sys.exit(str(err) or "Avbrutet.")
    elif command in with_path:
        try:
            _backup(command, args.path)
        except backup.Problem as err:
            sys.exit(str(err))
    else:
        import uvicorn

        _unlock()
        uvicorn.run(
            "max_lite.app:app",
            host=config.HOST,
            port=config.PORT,
            log_level="info",
            access_log=False,
            timeout_graceful_shutdown=3,
        )


def _unlock() -> None:
    try:
        vault.take_key()
    except vault.Problem as err:
        sys.exit(str(err))


def _password(command: str, origin: Path | None) -> None:
    """The key goes to the start script, and is never shown."""
    try:
        if command == "byt-las":
            vault.change_password()
            return
        key = vault.ask_key(origin)
    except (vault.Problem, OSError, EOFError, KeyboardInterrupt) as err:
        sys.exit(str(err) or "Avbrutet.")
    if key and not sys.stdout.isatty():
        print(key.hex())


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
