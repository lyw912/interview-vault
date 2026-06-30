from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlencode
from xml.etree import ElementTree

import httpx

from job_intel.connectors.base import (
    CommentPolicy,
    CommentSnapshot,
    ConnectorCapability,
    ConnectorHealth,
    ConnectorStatus,
    DiscoveryResult,
    FetchedSnapshot,
    NormalizedSourceItem,
    SearchQuery,
    SourceRef,
)
from job_intel.db.models import ConnectorErrorCode

SOURCE_ID = "arxiv"
ARXIV_QUERY_ENDPOINT = "https://export.arxiv.org/api/query"
ATOM_NS = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"
XML_NS = {"atom": ATOM_NS, "arxiv": ARXIV_NS}


@dataclass(frozen=True)
class ArxivConnectorError(RuntimeError):
    error_code: ConnectorErrorCode
    message: str


class ArxivConnector:
    source_id = SOURCE_ID
    capabilities = {
        ConnectorCapability.SEARCH,
        ConnectorCapability.FETCH_DETAIL,
        ConnectorCapability.NORMALIZE,
    }

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        user_agent: str = "job-intel-local/0.1",
    ) -> None:
        self._owns_client = client is None
        self.client = client or httpx.Client(headers={"User-Agent": user_agent}, timeout=10.0)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(self, query: SearchQuery) -> list[DiscoveryResult]:
        try:
            response = self.client.get(
                ARXIV_QUERY_ENDPOINT,
                params=_query_params(query.query_text, limit=query.limit),
            )
        except httpx.TimeoutException as exc:
            raise ArxivConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ArxivConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        if response.status_code == 429:
            raise ArxivConnectorError(
                ConnectorErrorCode.RATE_LIMITED,
                "arXiv API returned HTTP 429",
            )
        if response.status_code >= 500:
            raise ArxivConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                f"arXiv API returned HTTP {response.status_code}",
            )
        if response.status_code == 404:
            raise ArxivConnectorError(ConnectorErrorCode.NOT_FOUND, "arXiv API returned HTTP 404")
        return normalize_arxiv_atom_feed(response.text)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        item_id = _arxiv_id_from_ref(ref)
        if item_id is None:
            raise ArxivConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "arXiv source ref must include arxiv:<id> platform id",
            )
        try:
            response = self.client.get(
                ARXIV_QUERY_ENDPOINT,
                params={"id_list": item_id, "max_results": "1"},
            )
        except httpx.TimeoutException as exc:
            raise ArxivConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ArxivConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        if response.status_code >= 500:
            raise ArxivConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                f"arXiv API returned HTTP {response.status_code}",
            )
        return FetchedSnapshot(
            source_ref=ref,
            fetch_mode="api",
            status="success",
            raw_payload=response.text,
        )

    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot:
        return CommentSnapshot(source_ref=ref, comments=[], partial=True)

    def normalize(self, raw: Any) -> NormalizedSourceItem:
        if not isinstance(raw, str):
            raise ArxivConnectorError(ConnectorErrorCode.SCHEMA_CHANGED, "raw item must be XML")
        results = normalize_arxiv_atom_feed(raw)
        if not results or results[0].raw_payload is None:
            raise ArxivConnectorError(ConnectorErrorCode.PARSE_EMPTY, "missing arXiv entry")
        first = results[0]
        metadata = first.raw_payload
        assert metadata is not None
        return NormalizedSourceItem(
            source_ref=SourceRef(
                source_id=SOURCE_ID,
                canonical_url=first.canonical_url,
                platform_item_id=str(metadata["platform_item_id"]),
            ),
            title=first.title,
            text=first.snippet,
            metadata=metadata,
        )

    def healthcheck(self) -> ConnectorHealth:
        try:
            results = self.search(
                SearchQuery(source_id=SOURCE_ID, query_text="all:agent evaluation", limit=1)
            )
        except ArxivConnectorError as exc:
            return ConnectorHealth(
                source_id=SOURCE_ID,
                status=ConnectorStatus.UNAVAILABLE,
                checked_at=datetime.now().astimezone(),
                message=f"{exc.error_code}: {exc.message}",
            )
        return ConnectorHealth(
            source_id=SOURCE_ID,
            status=ConnectorStatus.OK,
            checked_at=datetime.now().astimezone(),
            message=f"arXiv search reachable; normalized {len(results)} result(s)",
        )


def build_arxiv_query_url(query_text: str, *, limit: int = 20, start: int = 0) -> str:
    params = _query_params(query_text, limit=limit, start=start)
    return f"{ARXIV_QUERY_ENDPOINT}?{urlencode(params)}"


def normalize_arxiv_atom_feed(xml_text: str) -> list[DiscoveryResult]:
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError as exc:
        raise ArxivConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            f"invalid arXiv Atom XML: {exc}",
        ) from exc
    entries = root.findall("atom:entry", XML_NS)
    results: list[DiscoveryResult] = []
    for entry in entries:
        result = _normalize_entry(entry)
        if result is not None:
            results.append(result)
    return results


def _query_params(query_text: str, *, limit: int, start: int = 0) -> dict[str, str]:
    search_query = query_text if ":" in query_text else f"all:{query_text}"
    return {
        "search_query": search_query,
        "start": str(start),
        "max_results": str(limit),
    }


def _normalize_entry(entry: ElementTree.Element) -> DiscoveryResult | None:
    title = _entry_text(entry, "title")
    canonical_url = _entry_text(entry, "id")
    summary = _entry_text(entry, "summary")
    if title is None or canonical_url is None or summary is None:
        return None
    arxiv_id = canonical_url.rsplit("/", 1)[-1]
    authors = _authors(entry)
    primary_category = _primary_category(entry)
    categories = _categories(entry)
    return DiscoveryResult(
        source_id=SOURCE_ID,
        title=_clean_text(title),
        canonical_url=canonical_url,
        snippet=_clean_text(summary),
        author=", ".join(authors) if authors else None,
        published_at=_parse_datetime(_entry_text(entry, "published")),
        raw_payload={
            "platform_item_id": f"arxiv:{arxiv_id}",
            "item_type": "paper",
            "arxiv_id": arxiv_id,
            "authors": authors,
            "updated_at": _entry_text(entry, "updated"),
            "primary_category": primary_category,
            "categories": categories,
            "pdf_url": _pdf_url(entry),
            "doi": _arxiv_text(entry, "doi"),
            "raw_id": canonical_url,
        },
    )


def _entry_text(entry: ElementTree.Element, tag: str) -> str | None:
    node = entry.find(f"atom:{tag}", XML_NS)
    if node is None or node.text is None:
        return None
    text = node.text.strip()
    return text if text else None


def _arxiv_text(entry: ElementTree.Element, tag: str) -> str | None:
    node = entry.find(f"arxiv:{tag}", XML_NS)
    if node is None or node.text is None:
        return None
    text = node.text.strip()
    return text if text else None


def _authors(entry: ElementTree.Element) -> list[str]:
    authors: list[str] = []
    for author in entry.findall("atom:author", XML_NS):
        name = author.find("atom:name", XML_NS)
        if name is not None and name.text:
            authors.append(_clean_text(name.text))
    return authors


def _primary_category(entry: ElementTree.Element) -> str | None:
    node = entry.find("arxiv:primary_category", XML_NS)
    return node.get("term") if node is not None else None


def _categories(entry: ElementTree.Element) -> list[str]:
    values: list[str] = []
    for node in entry.findall("atom:category", XML_NS):
        term = node.get("term")
        if term:
            values.append(term)
    return values


def _pdf_url(entry: ElementTree.Element) -> str | None:
    for link in entry.findall("atom:link", XML_NS):
        if link.get("type") == "application/pdf" or link.get("title") == "pdf":
            return link.get("href")
    return None


def _parse_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _clean_text(value: str) -> str:
    return " ".join(value.split())


def _arxiv_id_from_ref(ref: SourceRef) -> str | None:
    platform_item_id = ref.platform_item_id
    if platform_item_id and platform_item_id.startswith("arxiv:"):
        return platform_item_id.split(":", 1)[1]
    return None
