from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BrowserLoginTarget:
    name: str
    url: str
    output_file: str
    request_output_file: str
    referer: str
    cookie_domains: tuple[str, ...]
    capture_url_part: str | None = None
    after_login_url: str | None = None


TARGETS = {
    "zhihu": BrowserLoginTarget(
        name="zhihu",
        url="https://www.zhihu.com/signin",
        output_file="zhihu.headers",
        request_output_file="zhihu.request.json",
        referer="https://www.zhihu.com/search?q=AI%20Agent%20%E9%9D%A2%E8%AF%95&type=content",
        cookie_domains=(".zhihu.com", "zhihu.com"),
        capture_url_part="/api/v4/search_v3",
        after_login_url="https://www.zhihu.com/search?q=AI%20Agent%20%E9%9D%A2%E8%AF%95&type=content",
    ),
    "nowcoder": BrowserLoginTarget(
        name="nowcoder",
        url="https://www.nowcoder.com/login",
        output_file="nowcoder.headers",
        request_output_file="nowcoder.request.json",
        referer="https://www.nowcoder.com/search/all?type=all&query=%E5%90%8E%E7%AB%AF%20%E9%9D%A2%E7%BB%8F&searchType=undefined",
        cookie_domains=(".nowcoder.com", "nowcoder.com"),
        capture_url_part="/api/sparta/pc/search",
        after_login_url="https://www.nowcoder.com/search/all?type=all&query=%E5%90%8E%E7%AB%AF%20%E9%9D%A2%E7%BB%8F&searchType=undefined",
    ),
    "leetcode": BrowserLoginTarget(
        name="leetcode",
        url="https://leetcode.cn/accounts/login/",
        output_file="leetcode.headers",
        request_output_file="leetcode.request.json",
        referer="https://leetcode.cn/discuss/",
        cookie_domains=(".leetcode.cn", "leetcode.cn"),
        capture_url_part="/graphql",
        after_login_url="https://leetcode.cn/discuss/",
    ),
}


async def export_login_headers(
    *,
    target_name: str,
    secrets_dir: Path,
    headless: bool = False,
    wait_seconds: int = 300,
) -> Path:
    try:
        from playwright.async_api import Request, async_playwright
    except ImportError as exc:  # pragma: no cover - exercised only without optional extra
        msg = "Playwright is not installed. Run: uv sync --extra playwright"
        raise RuntimeError(msg) from exc

    target = TARGETS[target_name]
    secrets_dir.mkdir(parents=True, exist_ok=True)
    output_path = secrets_dir / target.output_file
    request_output_path = secrets_dir / target.request_output_file

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=headless)
        context = await browser.new_context()
        page = await context.new_page()
        captured_headers: dict[str, str] = {}
        captured_request: dict[str, object] = {}

        async def capture_request(request: Request) -> None:
            request_url = request.url
            if target.capture_url_part is None or target.capture_url_part not in request_url:
                return
            try:
                headers = await request.all_headers()
            except Exception:
                return
            captured_headers.clear()
            captured_headers.update({str(key): str(value) for key, value in headers.items()})
            captured_request.clear()
            captured_request.update(
                {
                    "method": request.method,
                    "url": request_url,
                    "headers": _sanitize_headers(headers),
                    "post_data": _safe_post_data(request.post_data),
                }
            )

        page.on("request", capture_request)
        await page.goto(target.url, wait_until="domcontentloaded")
        print(f"Opened {target.url}")
        print(f"Log in manually. Export will start after login cookies appear or {wait_seconds}s.")
        deadline = time.monotonic() + wait_seconds
        cookie_header = ""
        login_confirmed = False
        while time.monotonic() < deadline:
            cookies = await context.cookies()
            cookie_header = _cookie_header(cookies, target.cookie_domains)
            if await _login_confirmed(target.name, context, page, cookies):
                login_confirmed = True
                break
            await asyncio.sleep(2)
        if not login_confirmed:
            await browser.close()
            msg = (
                f"Login was not confirmed for {target.name} within {wait_seconds}s; "
                "no headers were exported."
            )
            raise RuntimeError(msg)
        if target.after_login_url:
            await page.goto(target.after_login_url, wait_until="domcontentloaded")
            await asyncio.sleep(5)
        user_agent = await page.evaluate("() => navigator.userAgent")
        cookies = await context.cookies()
        cookie_header = _cookie_header(cookies, target.cookie_domains)
        if not cookie_header:
            await browser.close()
            msg = f"No cookies found for {target.name}; login may not have completed."
            raise RuntimeError(msg)
        lines = _header_lines(captured_headers)
        if not lines:
            lines = [
                f"User-Agent: {user_agent}",
                f"Cookie: {cookie_header}",
                f"Referer: {target.referer}",
            ]
        if target.name == "leetcode":
            csrf_token = _cookie_value(cookies, "csrftoken", target.cookie_domains)
            if csrf_token:
                lines.append(f"x-csrftoken: {csrf_token}")
        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if captured_request:
            request_output_path.write_text(
                json.dumps(captured_request, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        await browser.close()
    return output_path


def _header_lines(headers: Mapping[str, str]) -> list[str]:
    skipped = {
        "accept-encoding",
        "content-length",
        "host",
        "connection",
    }
    lines: list[str] = []
    for key, value in headers.items():
        lowered = key.lower()
        if lowered in skipped or lowered.startswith(":"):
            continue
        if value:
            lines.append(f"{key}: {value}")
    return lines


def _sanitize_headers(headers: Mapping[str, str]) -> dict[str, str]:
    sensitive = {"authorization", "cookie", "x-csrftoken", "x-xsrf-token"}
    sanitized: dict[str, str] = {}
    for key, value in headers.items():
        lowered = key.lower()
        if lowered in sensitive or "token" in lowered or "cookie" in lowered:
            sanitized[str(key)] = "<redacted>"
            continue
        sanitized[str(key)] = str(value)
    return sanitized


def _safe_post_data(post_data: str | None, *, max_chars: int = 4000) -> str | None:
    if post_data is None:
        return None
    if len(post_data) <= max_chars:
        return post_data
    return f"{post_data[:max_chars]}...<truncated>"


def _has_login_cookie(target_name: str, cookies: Sequence[Mapping[str, object]]) -> bool:
    expected_by_target = {
        "zhihu": {"z_c0"},
        "nowcoder": {"NOWCODERUID", "NOWCODERCLINETID", "NOWCODER_SESSION"},
        "leetcode": {"LEETCODE_SESSION"},
    }
    expected = expected_by_target[target_name]
    names = {str(cookie.get("name") or "") for cookie in cookies}
    return bool(expected & names)


async def _login_confirmed(
    target_name: str,
    context: object,
    page: object,
    cookies: Sequence[Mapping[str, object]],
) -> bool:
    if target_name == "nowcoder":
        return await _nowcoder_login_confirmed(context)
    if target_name == "leetcode":
        return await _leetcode_login_confirmed(page)
    return _has_login_cookie(target_name, cookies)


async def _nowcoder_login_confirmed(context: object) -> bool:
    try:
        response = await context.request.get(  # type: ignore[attr-defined]
            f"https://www.nowcoder.com/profile/user-info-v2?_={int(time.time() * 1000)}"
        )
        if response.status != 200:
            return False
        payload = await response.json()
    except Exception:
        return False
    if not isinstance(payload, dict):
        return False
    return payload.get("code") == 0 and isinstance(payload.get("data"), dict)


async def _leetcode_login_confirmed(page: object) -> bool:
    try:
        payload = await page.evaluate(  # type: ignore[attr-defined]
            """async () => {
                const response = await fetch('/graphql/', {
                    method: 'POST',
                    credentials: 'include',
                    headers: { 'content-type': 'application/json' },
                    body: JSON.stringify({
                        operationName: 'globalData',
                        variables: {},
                        query: [
                            'query globalData {',
                            'userStatus { isSignedIn username realName userSlug }',
                            '}'
                        ].join(' ')
                    })
                });
                if (response.status !== 200) {
                    return null;
                }
                return await response.json();
            }"""
        )
    except Exception:
        return False
    if not isinstance(payload, dict):
        return False
    data = payload.get("data")
    if not isinstance(data, dict):
        return False
    user_status = data.get("userStatus")
    if not isinstance(user_status, dict):
        return False
    return user_status.get("isSignedIn") is True


def _cookie_header(cookies: Sequence[Mapping[str, object]], domains: tuple[str, ...]) -> str:
    pairs: list[str] = []
    for cookie in cookies:
        domain = str(cookie.get("domain") or "")
        name = str(cookie.get("name") or "")
        value = str(cookie.get("value") or "")
        if not name or not _domain_matches(domain, domains):
            continue
        pairs.append(f"{name}={value}")
    return "; ".join(pairs)


def _cookie_value(
    cookies: Sequence[Mapping[str, object]],
    name: str,
    domains: tuple[str, ...],
) -> str | None:
    for cookie in cookies:
        if str(cookie.get("name") or "") != name:
            continue
        if _domain_matches(str(cookie.get("domain") or ""), domains):
            return str(cookie.get("value") or "")
    return None


def _domain_matches(domain: str, allowed_domains: tuple[str, ...]) -> bool:
    normalized = domain.lstrip(".")
    return any(normalized == allowed.lstrip(".") for allowed in allowed_domains)
