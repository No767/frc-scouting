import sys
from pathlib import Path

import zxingcpp
from PIL import Image

image = Image.open(sys.argv[1]).convert("RGB")
code = zxingcpp.read_barcodes(image)[0]
Path("/tmp/scanner-input").write_bytes(code.bytes + b"\r\n")
