from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

import msgspec

try:
    import zxingcpp
    from PIL import Image
except ImportError:
    msg = "Pillow and zxingcpp are not installed. Install via the [read] group"
    raise RuntimeError(msg)


CONFIG_PATH = Path(sys.prefix).with_name("config.yml")


class Arguments(argparse.Namespace):
    image: Path


class SimpleScannerConfig(msgspec.Struct, frozen=True):
    serial_port: str

    @classmethod
    def load_from_file(cls, path: Optional[Path]) -> SimpleScannerConfig:
        if not path:
            msg = "Config file not found"
            raise FileNotFoundError(msg)

        with path.open("rb") as f:
            return msgspec.yaml.decode(f.read(), type=SimpleScannerConfig)


def main(config: SimpleScannerConfig, image: Path) -> None:
    extracted_image = Image.open(image).convert("RGB")
    code = zxingcpp.read_barcodes(extracted_image, try_denoise=True)[0]
    Path(config.serial_port).write_bytes(code.bytes + b"\r\n")


if __name__ == "__main__":
    config = SimpleScannerConfig.load_from_file(CONFIG_PATH)

    parser = argparse.ArgumentParser(description="Read a QR code from an image")
    parser.add_argument("image", type=Path, help="image containing the QR code")
    args = parser.parse_args(namespace=Arguments)

    main(config, args.image)
