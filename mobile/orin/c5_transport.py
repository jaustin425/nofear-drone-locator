"""C5 HTTPS transport reused from the AetherLink Scout handoff."""

from dataclasses import dataclass, field
import http.client
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit


ENDPOINT_PATH = '/v1/scout/detections'


@dataclass(frozen=True)
class AwarenessConfig:
    host: str
    port: int
    token: str = field(repr=False)


def read_awareness_config(path):
    with os.fdopen(os.open(Path(path), os.O_RDONLY | os.O_NONBLOCK), 'rb') as source:
        mode = os.fstat(source.fileno()).st_mode
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) & 0o077:
            raise ValueError('Use a private C5 Awareness configuration file.')
        contents = source.read(8193)
    if len(contents) > 8192:
        raise ValueError('C5 Awareness configuration is too large.')
    config = json.loads(contents)
    if not isinstance(config, dict) or set(config) != {'url', 'token'}:
        raise ValueError('C5 Awareness configuration requires a URL and sensor token.')
    url, token = config['url'], config['token']
    if not isinstance(url, str) or not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', token):
        raise ValueError('C5 Awareness sensor configuration is invalid.')
    endpoint = urlsplit(url)
    if (endpoint.scheme != 'https' or not endpoint.hostname or endpoint.username is not None
            or endpoint.password is not None or endpoint.path not in ('', '/')
            or endpoint.query or endpoint.fragment or endpoint.port == 0):
        raise ValueError('Use the C5 Awareness location service HTTPS origin.')
    return AwarenessConfig(endpoint.hostname, endpoint.port or 443, token)


def put_awareness_snapshot(config, payload):
    """Use verified HTTPS and handle the response without following redirects."""
    body = json.dumps(payload, allow_nan=False, separators=(',', ':')).encode()
    connection = http.client.HTTPSConnection(config.host, config.port, timeout=3)
    try:
        connection.request('PUT', ENDPOINT_PATH, body, {
            'Authorization': f'Bearer {config.token}',
            'Content-Type': 'application/json',
        })
        response = connection.getresponse()
        if response.status != 200 or json.loads(response.read(4096)).get('accepted') is not True:
            raise OSError('C5 Awareness rejected the update.')
    finally:
        connection.close()
