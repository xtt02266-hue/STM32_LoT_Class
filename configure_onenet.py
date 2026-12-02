"""Run locally with Python 3, then rebuild the CMake project."""
import base64
import hashlib
import hmac
import re
import time
from getpass import getpass
from pathlib import Path
from urllib.parse import urlencode


def c_string(value):
    # Byte escapes also preserve UTF-8 Wi-Fi names in ARMCC's source encoding.
    return '"' + ''.join("\\%03o" % byte for byte in value.encode("utf-8")) + '"'


def main():
    header = Path(__file__).parent / "User" / "onenet" / "onenet_config.h"
    source = header if header.exists() else header.with_name("onenet_config.example.h")
    config = source.read_text(encoding="utf-8")
    product, device = [re.search(r'^#define ' + key + r' "([^"]+)"', config, re.M)[1]
                       for key in ("ONENET_PRODUCT_ID", "ONENET_DEVICE_NAME")]
    print(f"OneNET: {product} / {device}")
    ssid = input("Wi-Fi SSID: ")
    password = getpass("Wi-Fi password: ")
    if not 1 <= len(ssid.encode()) <= 32 or len(password.encode()) > 64:
        raise SystemExit("Invalid Wi-Fi name or password length.")
    if any(c in ssid + password for c in ('"', '\\', ',', '\r', '\n')):
        raise SystemExit("The course AT driver requires Wi-Fi credentials without quotes, commas or backslashes.")
    key = base64.b64decode(getpass("OneNET device key (base64): ").strip(), validate=True)
    if not key:
        raise SystemExit("Device key is empty.")
    version, method = "2018-10-31", "sha1"
    resource = f"products/{product}/devices/{device}"
    expiry = str(int(time.time()) + 30 * 24 * 3600)
    message = "\n".join((expiry, method, resource, version)).encode()
    signature = base64.b64encode(hmac.new(key, message, hashlib.sha1).digest()).decode()
    token = urlencode(dict(version=version, res=resource, et=expiry, method=method, sign=signature))
    for name, value in (("WIFI_SSID", ssid), ("WIFI_PASSWORD", password), ("ONENET_TOKEN", token)):
        config, count = re.subn(r'^#define ' + name + r' .*$', lambda _: f"#define {name} {c_string(value)}",
                                config, count=1, flags=re.M)
        if count != 1:
            raise SystemExit("Missing field: " + name)
    header.write_text(config, encoding="utf-8")
    print("Saved local Wi-Fi settings and a 30-day token. Rebuild using the VS Code task or cmake --build build-cmake.")


if __name__ == "__main__":
    main()

