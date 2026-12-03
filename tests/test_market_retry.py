from unittest.mock import patch

import httpx
import pytest

from ops.retry_market_stage import SOURCE, retrying_send


def test_temporary_provider_failure_retries_identical_read_and_returns_real_response():
    requests, replies, pauses = [], [], []
    def transport(request):
        requests.append((request.method, str(request.url), request.content))
        response = httpx.Response(503 if len(requests) == 1 else 200, json=[])
        replies.append(response)
        return response
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        with patch.object(httpx.Client, 'send', retrying_send(httpx.Client.send, pauses.append)):
            result = client.post(SOURCE, json={'symbols': ['FPT'], 'timeFrame': 'ONE_DAY'})
    assert result is replies[-1] and result.status_code == 200
    assert len(requests) == 2 and requests[0] == requests[1]
    assert pauses == [30] and replies[0].is_closed


@pytest.mark.parametrize('status', [400, 401, 403, 429])
def test_access_rate_and_validation_errors_are_never_retried(status):
    calls, pauses = [], []
    def transport(request):
        calls.append(request)
        return httpx.Response(status)
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        with patch.object(httpx.Client, 'send', retrying_send(httpx.Client.send, pauses.append)):
            result = client.post(SOURCE)
    assert result.status_code == status and len(calls) == 1 and pauses == []


def test_exhausted_provider_failure_still_fails_without_fallback_data():
    calls, pauses = [], []
    def transport(request):
        calls.append(request)
        return httpx.Response(503)
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        with patch.object(httpx.Client, 'send', retrying_send(httpx.Client.send, pauses.append)):
            result = client.post(SOURCE)
            with pytest.raises(httpx.HTTPStatusError):
                result.raise_for_status()
    assert len(calls) == 3 and pauses == [30, 60]


def test_transport_timeout_is_bounded_and_unrelated_endpoints_are_not_retried():
    calls, pauses = [], []
    def transport(request):
        calls.append(request)
        raise httpx.ReadTimeout('Test transport timeout', request=request)
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        with patch.object(httpx.Client, 'send', retrying_send(httpx.Client.send, pauses.append)):
            with pytest.raises(httpx.ReadTimeout):
                client.post(SOURCE)
            assert len(calls) == 3 and pauses == [30, 60]
            with pytest.raises(httpx.ReadTimeout):
                client.post('https://example.com/other')
    assert len(calls) == 4 and pauses == [30, 60]
