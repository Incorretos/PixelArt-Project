"""Ponto de entrada do estúdio."""
import sys


def main():
    if len(sys.argv) > 1:
        from .transport import cli
        return cli(sys.argv[1:])
    from .ui.main import start
    return start()


if __name__ == "__main__":
    raise SystemExit(main())
