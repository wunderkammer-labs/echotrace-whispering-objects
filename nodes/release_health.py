import argparse
from pathlib import Path

from hub import __version__


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "check"))
    parser.add_argument("version")
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.version != __version__ or not args.root.is_dir():
        raise ValueError("The installed object package does not match the release.")
    from bleak import BleakScanner  # type: ignore[import-not-found]
    from gpiozero.pins.lgpio import LGPIOFactory  # type: ignore[import-not-found]
    from sounddevice import RawOutputStream  # type: ignore[import-not-found]

    from nodes.main import serve

    if not all(callable(value) for value in (BleakScanner, LGPIOFactory, RawOutputStream, serve)):
        raise ValueError("The object runtime is missing a required device library.")


if __name__ == "__main__":
    main()
