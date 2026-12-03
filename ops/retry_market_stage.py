"""Run an unchanged Paper stage with bounded retries for read-only history.

Never retries access/rate-limit errors or changes responses/market records.
Keeping this transport wrapper separate preserves the trading model digest.
"""
from functools import wraps
from pathlib import Path
import runpy
import sys
import time
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
SOURCE = httpx.URL('https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart')
DELAYS = (30, 60)
TRANSIENT = (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)


def retrying_send(send, pause=time.sleep):
    @wraps(send)
    def wrapped(client, request, *args, **kwargs):
        if request.method != 'POST' or request.url != SOURCE:
            return send(client, request, *args, **kwargs)
        for attempt in range(len(DELAYS) + 1):
            try:
                response = send(client, request, *args, **kwargs)
            except TRANSIENT as error:
                if attempt == len(DELAYS):
                    raise
                reason = type(error).__name__
            else:
                if response.status_code not in (502, 503, 504) or attempt == len(DELAYS):
                    return response
                reason = str(response.status_code)
                response.close()
            delay = DELAYS[attempt]
            print(f'Vietcap history temporarily unavailable ({reason}); '
                  f'retry {attempt + 2}/3 in {delay}s', flush=True)
            pause(delay)
    return wrapped


def main(argv):
    if not argv or argv[0] not in ('paper_replay.py', 'paper_pipeline_stage.py'):
        raise SystemExit('Expected a supported Paper stage')
    sys.path.insert(0, str(ROOT))
    sys.argv = [str(ROOT / argv[0]), *argv[1:]]
    with patch.object(httpx.Client, 'send', retrying_send(httpx.Client.send)):
        runpy.run_path(sys.argv[0], run_name='__main__')


if __name__ == '__main__':
    main(sys.argv[1:])
