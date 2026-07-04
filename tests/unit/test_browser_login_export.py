from job_intel.tools.browser_login_export import (
    TARGETS,
    _has_login_cookie,
    _safe_post_data,
    _sanitize_headers,
)


def test_leetcode_browser_login_target_uses_china_site() -> None:
    target = TARGETS["leetcode"]

    assert target.url == "https://leetcode.cn/accounts/login/"
    assert target.referer == "https://leetcode.cn/discuss/"
    assert target.after_login_url == "https://leetcode.cn/discuss/"
    assert target.cookie_domains == (".leetcode.cn", "leetcode.cn")
    assert target.request_output_file == "leetcode.request.json"


def test_sanitize_headers_redacts_credentials() -> None:
    headers = _sanitize_headers(
        {
            "authorization": "Bearer secret",
            "cookie": "session=secret",
            "x-csrftoken": "csrf",
            "user-agent": "Mozilla/5.0",
        }
    )

    assert headers["authorization"] == "<redacted>"
    assert headers["cookie"] == "<redacted>"
    assert headers["x-csrftoken"] == "<redacted>"
    assert headers["user-agent"] == "Mozilla/5.0"


def test_safe_post_data_truncates_long_body() -> None:
    post_data = _safe_post_data("a" * 10, max_chars=5)

    assert post_data == "aaaaa...<truncated>"


def test_leetcode_login_cookie_rejects_china_site_analytics_cookie() -> None:
    assert _has_login_cookie("leetcode", [{"name": "gr_user_id"}]) is False
    assert _has_login_cookie("leetcode", [{"name": "LEETCODE_SESSION"}]) is True
