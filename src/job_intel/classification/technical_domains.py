from collections.abc import Iterable

TECHNICAL_DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ai_agent": ("agent", "智能体", "ai 应用", "ai application", "tool call", "工具调用"),
    "agent_eval": ("eval", "evaluation", "评测", "评估", "质量评估"),
    "rag": ("rag", "retrieval", "向量检索", "召回", "embedding", "知识库"),
    "tool_calling": ("tool call", "tool-call", "工具调用", "function calling"),
    "workflow_orchestration": ("workflow", "编排", "dag", "orchestration"),
    "memory": ("memory", "记忆", "上下文管理"),
    "prompt_injection": ("prompt injection", "prompt 注入", "提示词注入", "越狱"),
    "safety": ("safety", "安全护栏", "guardrail", "unsafe"),
    "go_backend": ("go ", "golang", "go语言", "go 语言"),
    "go_runtime": ("runtime", "goroutine", "gmp", "gc", "scheduler", "调度器"),
    "performance": ("performance", "性能", "latency", "延迟", "吞吐", "瓶颈"),
    "pprof": ("pprof", "火焰图", "profiling", "profile"),
    "distributed_systems": ("distributed", "分布式", "一致性", "可用性", "容量"),
    "consistency": (
        "consistency",
        "consistent",
        "一致性",
        "事务",
        "幂等",
        "补偿",
        "exactly-once",
    ),
    "availability": ("availability", "可用性", "容灾", "故障恢复"),
    "cache": ("cache", "缓存", "缓存一致"),
    "database": ("database", "数据库", "db", "mysql", "postgres", "postgresql", "sql"),
    "transaction": ("transaction", "事务", "隔离级别", "mvcc", "锁"),
    "redis": ("redis", "缓存击穿", "缓存穿透", "缓存雪崩"),
    "message_queue": ("message queue", "mq", "消息队列", "queue", "队列"),
    "kafka": ("kafka", "consumer", "producer", "backpressure"),
    "rate_limiting": ("rate limit", "rate limiting", "限流"),
    "degradation": ("degrade", "degradation", "降级", "熔断"),
    "idempotency": ("idempotent", "idempotency", "幂等"),
    "observability": (
        "observability",
        "可观测",
        "监控",
        "monitoring",
        "告警",
        "dashboard",
        "metrics",
        "trace",
    ),
    "tracing": ("trace", "tracing", "span", "链路追踪"),
    "metrics": ("metrics", "指标", "prometheus"),
    "production_debugging": ("production", "线上", "排障", "debugging", "事故", "rollback", "回滚"),
    "risk_control": ("risk", "风控", "反作弊", "设备指纹", "规则引擎"),
    "security": ("security", "安全", "审计", "权限", "permission"),
    "ecommerce": ("ecommerce", "电商", "交易", "订单", "履约"),
    "payment": ("payment", "支付", "账务"),
    "inventory": ("inventory", "库存"),
}
TECHNICAL_DOMAIN_VALUES = frozenset(TECHNICAL_DOMAIN_KEYWORDS)


def classify_technical_domains(*texts: str, existing: Iterable[str] = ()) -> list[str]:
    combined = " ".join(text for text in texts if text).lower()
    domains = _validated_existing(existing)
    for domain, keywords in TECHNICAL_DOMAIN_KEYWORDS.items():
        if domain in domains:
            continue
        if any(keyword.lower() in combined for keyword in keywords):
            domains.append(domain)
    _append_derived(domains)
    return domains


def _append_derived(domains: list[str]) -> None:
    derived_rules = {
        "ai_agent": ("agent_eval", "rag", "tool_calling", "workflow_orchestration"),
        "distributed_systems": (
            "availability",
            "cache",
            "consistency",
            "degradation",
            "idempotency",
            "kafka",
            "message_queue",
            "rate_limiting",
        ),
        "message_queue": ("kafka",),
        "observability": ("tracing", "metrics"),
    }
    for derived, triggers in derived_rules.items():
        if derived in domains:
            continue
        if any(trigger in domains for trigger in triggers):
            domains.append(derived)


def _validated_existing(existing: Iterable[str]) -> list[str]:
    domains = list(dict.fromkeys(existing))
    unknown = [domain for domain in domains if domain not in TECHNICAL_DOMAIN_VALUES]
    if unknown:
        msg = f"unknown technical domain(s): {', '.join(unknown)}"
        raise ValueError(msg)
    return domains
