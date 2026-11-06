import httpx
import pytest

from quant_sys.transport import TushareTransport, TransportError


def transport(handler, **kwargs):
    return TushareTransport(
        "synthetic-secret", "https://example.test/", backend=httpx.MockTransport(handler), **kwargs
    )


def test_response_bound():
    with transport(lambda _: httpx.Response(200, content=b"x" * 101), max_response_bytes=100) as t:
        with pytest.raises(TransportError, match="response_too_large"):
            t.request("daily", {}, ())


def test_job_request_budget_includes_retries():
    calls = []
    with transport(
        lambda r: calls.append(r) or httpx.Response(429), max_requests=2, sleep=lambda _: None
    ) as t:
        with pytest.raises(TransportError, match="request_budget_exhausted"):
            t.request("daily", {}, ())
    assert len(calls) == 2


def test_deadline_and_safe_audit():
    now = [0]

    def handler(_):
        now[0] += 2
        return httpx.Response(
            200, json={"code": 0, "msg": "synthetic-secret", "data": {"fields": [], "items": []}}
        )

    with transport(handler, total_timeout=1, clock=lambda: now[0]) as t:
        with pytest.raises(TransportError, match="deadline_exceeded"):
            t.request("daily", {}, ())
    with transport(
        lambda _: httpx.Response(
            200, json={"code": 0, "msg": "synthetic-secret", "data": {"fields": [], "items": []}}
        )
    ) as t:
        env = t.request_envelope("daily", {}, ())
        assert "synthetic-secret" not in repr(env)
        assert env["audit"]["response_hash"]


@pytest.mark.parametrize(
    "api,params", [("pro_bar", {}), ("daily", {"offset": "1"}), ("fund_daily", {"token": "secret"})]
)
def test_explicit_interface_params(api, params):
    with transport(lambda _: pytest.fail("must reject before network")) as t:
        with pytest.raises(TransportError):
            t.request(api, params, ())
