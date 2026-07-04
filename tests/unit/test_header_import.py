import json
from pathlib import Path

import pytest

from job_intel.tools.header_import import (
    HEADER_IMPORT_TARGETS,
    build_platform_headers,
    import_headers_from_text,
    parse_copied_headers,
)

LEETCODE_COPIED_HEADERS = """
请求 URL
https://leetcode.cn/graphql/
请求方法
POST
状态代码
200 OK
set-cookie
csrftoken=response-cookie; Domain=.leetcode.cn
:authority
leetcode.cn
:method
POST
accept
*/*
content-type
application/json
cookie
gr_user_id=analytics; csrftoken=csrf-token; LEETCODE_SESSION=fake-session
referer
https://leetcode.cn/discuss/
user-agent
Mozilla/5.0 Test Browser
x-operation-name
anonymous
"""


def test_parse_copied_headers_handles_devtools_two_line_format() -> None:
    headers = parse_copied_headers(LEETCODE_COPIED_HEADERS)

    assert headers["cookie"].endswith("LEETCODE_SESSION=fake-session")
    assert headers["referer"] == "https://leetcode.cn/discuss/"
    assert headers["user-agent"] == "Mozilla/5.0 Test Browser"
    assert "set-cookie" not in headers
    assert ":authority" not in headers


def test_build_leetcode_headers_derives_csrf_from_cookie() -> None:
    headers = parse_copied_headers(LEETCODE_COPIED_HEADERS)
    normalized = build_platform_headers(HEADER_IMPORT_TARGETS["leetcode"], headers)

    assert normalized["cookie"].endswith("LEETCODE_SESSION=fake-session")
    assert normalized["x-csrftoken"] == "csrf-token"
    assert normalized["referer"] == "https://leetcode.cn/discuss/"


def test_import_headers_from_text_writes_header_file_and_redacted_metadata(
    tmp_path: Path,
) -> None:
    output_path = import_headers_from_text(
        platform_name="leetcode",
        secrets_dir=tmp_path,
        raw=LEETCODE_COPIED_HEADERS,
    )

    header_text = output_path.read_text(encoding="ascii")
    metadata = json.loads((tmp_path / "leetcode.request.json").read_text(encoding="utf-8"))

    assert output_path == tmp_path / "leetcode.headers"
    assert "Cookie: gr_user_id=analytics; csrftoken=csrf-token; LEETCODE_SESSION=fake-session" in (
        header_text
    )
    assert "X-Csrftoken: csrf-token" in header_text
    assert metadata["headers"]["Cookie"] == "<redacted>"
    assert metadata["headers"]["X-Csrftoken"] == "<redacted>"
    assert "fake-session" not in json.dumps(metadata)


def test_import_headers_rejects_missing_login_cookie(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="LEETCODE_SESSION"):
        import_headers_from_text(
            platform_name="leetcode",
            secrets_dir=tmp_path,
            raw="""
            user-agent
            Mozilla/5.0 Test Browser
            cookie
            csrftoken=csrf-token
            """,
        )
