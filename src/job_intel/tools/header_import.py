from __future__ import annotations

import json
import platform
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final


@dataclass(frozen=True)
class HeaderImportTarget:
    name: str
    output_file: str
    request_output_file: str
    default_referer: str
    required_cookie_markers: tuple[str, ...]
    csrf_cookie_name: str | None = None
    csrf_header_name: str | None = None


HEADER_IMPORT_TARGETS: Final[dict[str, HeaderImportTarget]] = {
    "zhihu": HeaderImportTarget(
        name="zhihu",
        output_file="zhihu.headers",
        request_output_file="zhihu.request.json",
        default_referer=(
            "https://www.zhihu.com/search?q=AI%20Agent%20%E9%9D%A2%E8%AF%95&type=content"
        ),
        required_cookie_markers=("z_c0=",),
    ),
    "nowcoder": HeaderImportTarget(
        name="nowcoder",
        output_file="nowcoder.headers",
        request_output_file="nowcoder.request.json",
        default_referer=(
            "https://www.nowcoder.com/search/all?type=all&query="
            "%E5%90%8E%E7%AB%AF%20%E9%9D%A2%E7%BB%8F&searchType=undefined"
        ),
        required_cookie_markers=("NOWCODERUID=", "NOWCODER_SESSION=", "NOWCODERCLINETID="),
    ),
    "leetcode": HeaderImportTarget(
        name="leetcode",
        output_file="leetcode.headers",
        request_output_file="leetcode.request.json",
        default_referer="https://leetcode.cn/discuss/",
        required_cookie_markers=("LEETCODE_SESSION=",),
        csrf_cookie_name="csrftoken",
        csrf_header_name="x-csrftoken",
    ),
}

_HEADER_NAME_PATTERN = re.compile(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]+$")
_PSEUDO_HEADER_NAMES = {":authority", ":method", ":path", ":scheme"}
_RESPONSE_OR_NOISY_HEADERS = {
    "access-control-allow-credentials",
    "access-control-allow-origin",
    "cf-cache-status",
    "cf-ray",
    "content-encoding",
    "content-security-policy",
    "cross-origin-opener-policy",
    "date",
    "referrer-policy",
    "server",
    "set-cookie",
    "strict-transport-security",
    "vary",
    "x-content-type-options",
    "x-frame-options",
}
_HEADER_ORDER = (
    "user-agent",
    "accept",
    "accept-language",
    "content-type",
    "origin",
    "referer",
    "x-csrftoken",
    "x-requested-with",
    "random-uuid",
    "cookie",
)


def import_headers_from_clipboard(*, platform_name: str, secrets_dir: Path) -> Path:
    raw = read_clipboard_text()
    return import_headers_from_text(platform_name=platform_name, secrets_dir=secrets_dir, raw=raw)


def import_headers_from_text(*, platform_name: str, secrets_dir: Path, raw: str) -> Path:
    target = _target(platform_name)
    headers = parse_copied_headers(raw)
    normalized = build_platform_headers(target, headers)
    output_path = secrets_dir / target.output_file
    request_output_path = secrets_dir / target.request_output_file
    secrets_dir.mkdir(parents=True, exist_ok=True)
    output_path.write_text(_header_file_text(normalized), encoding="ascii")
    request_output_path.write_text(
        json.dumps(_redacted_request_metadata(target, normalized), ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return output_path


def parse_copied_headers(raw: str) -> dict[str, str]:
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    headers: dict[str, str] = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        parsed = _parse_colon_header(line)
        if parsed is not None:
            key, value = parsed
            _maybe_add_header(headers, key, value)
            index += 1
            continue
        if _looks_like_header_name(line) and index + 1 < len(lines):
            key = line
            value = lines[index + 1]
            _maybe_add_header(headers, key, value)
            index += 2
            continue
        index += 1
    return headers


def build_platform_headers(
    target: HeaderImportTarget,
    headers: dict[str, str],
) -> dict[str, str]:
    cookie = headers.get("cookie", "")
    if not cookie or not any(marker in cookie for marker in target.required_cookie_markers):
        markers = ", ".join(target.required_cookie_markers)
        msg = f"{target.name} headers must include a Cookie value with one of: {markers}"
        raise ValueError(msg)
    if "user-agent" not in headers:
        msg = f"{target.name} headers must include User-Agent"
        raise ValueError(msg)
    if "referer" not in headers:
        headers["referer"] = target.default_referer
    if target.csrf_header_name and target.csrf_header_name not in headers:
        csrf = _cookie_value(cookie, target.csrf_cookie_name or "")
        if csrf:
            headers[target.csrf_header_name] = csrf
    if target.csrf_header_name and target.csrf_header_name not in headers:
        msg = f"{target.name} headers must include {target.csrf_header_name} or csrf cookie"
        raise ValueError(msg)
    return {
        key: headers[key]
        for key in _HEADER_ORDER
        if key in headers and headers[key] and key not in _RESPONSE_OR_NOISY_HEADERS
    }


def read_clipboard_text() -> str:
    if platform.system().lower() != "windows":
        msg = "clipboard import is currently supported on Windows; use --input-path instead"
        raise RuntimeError(msg)
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if not completed.stdout.strip():
        msg = "clipboard is empty"
        raise RuntimeError(msg)
    return completed.stdout


def _target(platform_name: str) -> HeaderImportTarget:
    try:
        return HEADER_IMPORT_TARGETS[platform_name]
    except KeyError as exc:
        names = ", ".join(sorted(HEADER_IMPORT_TARGETS))
        msg = f"platform must be one of: {names}"
        raise ValueError(msg) from exc


def _parse_colon_header(line: str) -> tuple[str, str] | None:
    if line.startswith(":"):
        return None
    key, separator, value = line.partition(":")
    if not separator or not _looks_like_header_name(key):
        return None
    return key, value.strip()


def _looks_like_header_name(value: str) -> bool:
    lowered = value.lower()
    if lowered in _PSEUDO_HEADER_NAMES:
        return True
    return bool(_HEADER_NAME_PATTERN.fullmatch(value)) and lowered not in _RESPONSE_OR_NOISY_HEADERS


def _maybe_add_header(headers: dict[str, str], key: str, value: str) -> None:
    lowered = key.strip().lower()
    if lowered in _PSEUDO_HEADER_NAMES or lowered in _RESPONSE_OR_NOISY_HEADERS:
        return
    if not lowered or not value:
        return
    headers[lowered] = value.strip()


def _cookie_value(cookie_header: str, name: str) -> str | None:
    if not name:
        return None
    for part in cookie_header.split(";"):
        key, separator, value = part.strip().partition("=")
        if separator and key == name:
            return value
    return None


def _header_file_text(headers: dict[str, str]) -> str:
    return "".join(f"{_canonical_header_name(key)}: {value}\n" for key, value in headers.items())


def _canonical_header_name(key: str) -> str:
    return "-".join(part.capitalize() for part in key.split("-"))


def _redacted_request_metadata(
    target: HeaderImportTarget,
    headers: dict[str, str],
) -> dict[str, object]:
    redacted_headers: dict[str, str] = {}
    for key, value in headers.items():
        if key == "cookie" or "token" in key or key == target.csrf_header_name:
            redacted_headers[_canonical_header_name(key)] = "<redacted>"
            continue
        redacted_headers[_canonical_header_name(key)] = value
    return {
        "platform": target.name,
        "headers": redacted_headers,
        "imported_at": datetime.now(UTC).isoformat(),
    }
