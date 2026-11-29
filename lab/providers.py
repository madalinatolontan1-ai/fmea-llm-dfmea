"""
Provider adapters. One uniform call signature across five APIs.

Deliberately built on plain HTTP rather than five vendor SDKs: fewer install
problems on Windows, one code path to audit, and the request body is visible
in the source so what was actually sent is never in doubt.

Every adapter returns a Completion carrying the raw text AND the provenance
needed to defend the number later: the exact model string the API echoed back,
token usage, latency, and the response id.
"""

import os
import time
import json
import urllib.request
import urllib.error
import http.client
from dataclasses import dataclass, asdict, field


@dataclass
class Completion:
    text: str
    model_reported: str = ''
    response_id: str = ''
    usage: dict = field(default_factory=dict)
    latency_s: float = 0.0
    stop_reason: str = ''
    raw: dict = field(default_factory=dict)

    def to_dict(self):
        d = asdict(self)
        d.pop('raw', None)          # keep meta files small; raw kept in memory only
        return d


TRUNCATION_REASONS = {'max_tokens', 'length', 'MAX_TOKENS', 'MAX_OUTPUT_TOKENS'}


def is_truncated(stop_reason):
    return str(stop_reason) in TRUNCATION_REASONS


class ProviderError(RuntimeError):
    pass


def _post(url, payload, headers, timeout=900, method='POST'):
    """POST (or GET, with payload=None) and return parsed JSON.

    Raises ProviderError on any failure.

    EVERY transport failure must become a ProviderError. A socket-level
    TimeoutError is NOT a urllib.error.URLError -- it is a builtin OSError --
    so catching only URLError let a read timeout escape run_one's handler and
    kill an entire batch mid-run. Failures are meant to be recorded per run,
    not to end the experiment.
    """
    body = None if payload is None else json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode('utf-8')
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', errors='replace')[:2000]
        raise ProviderError(f'HTTP {e.code} from {url}: {detail}') from None
    except urllib.error.URLError as e:
        raise ProviderError(f'network error contacting {url}: {e.reason}') from None
    except (TimeoutError, ConnectionError, http.client.HTTPException, OSError) as e:
        raise ProviderError(
            f'{type(e).__name__} contacting {url}: {e} '
            f'(transient -- the run is recorded as failed and retried)') from None

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise ProviderError(
            f'malformed JSON from {url}: {e}; first 300 chars: {raw[:300]!r}') from None


import pathlib

ENV_FILE = pathlib.Path(__file__).resolve().parent.parent / '.env'
_env_cache = None


def load_env_file():
    """Read KEY=value lines from fmea_lab/.env.

    A file beats an environment variable here: it is set once instead of every
    session, it never passes through the console (so it cannot land in
    PowerShell history), and it is covered by .gitignore. An actual
    environment variable still wins if one is set, so CI or a one-off
    override behaves as expected.
    """
    global _env_cache
    if _env_cache is not None:
        return _env_cache
    _env_cache = {}
    if ENV_FILE.exists():
        for raw in ENV_FILE.read_text(encoding='utf-8-sig').splitlines():
            line = raw.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            name, _, val = line.partition('=')
            _env_cache[name.strip()] = val.strip().strip('"\'')
    return _env_cache


def key_source(env_name):
    """Return ('env'|'file'|None, value) -- says where a key came from."""
    v = os.environ.get(env_name, '').strip()
    if v:
        return 'env', v
    v = load_env_file().get(env_name, '').strip()
    if v:
        return 'file', v
    return None, ''


def _key(env_name):
    _src, k = key_source(env_name)
    if not k:
        raise ProviderError(
            f'{env_name} is not set.\n'
            f'  Easiest: put a line in {ENV_FILE}\n'
            f'      {env_name}=<your key>\n'
            f'  Or set it for this session only:\n'
            f'      PowerShell:   $env:{env_name} = "<your key>"\n'
            f'      Linux/macOS:  export {env_name}="<your key>"'
        )
    return k


# --------------------------------------------------------------------------
# Adapters
# --------------------------------------------------------------------------

def call_anthropic(prompt, model, env, temperature, max_tokens, top_p=None,
                   effort=None):
    # max_tokens is a hard cap on THINKING + ANSWER combined. Opus 5 and
    # Sonnet 5 use adaptive thinking at effort "high" by default, so a cap
    # sized for the table alone gets consumed by reasoning and the table is
    # truncated mid-row. Both models support 128K output; size generously.
    payload = {
        'model': model,
        'max_tokens': max_tokens,
        'temperature': temperature,
        'messages': [{'role': 'user', 'content': prompt}],
    }
    if top_p is not None:
        payload['top_p'] = top_p
    if effort:
        payload['output_config'] = {'effort': effort}
    t0 = time.time()
    r = _post(
        'https://api.anthropic.com/v1/messages',
        payload,
        {
            'content-type': 'application/json',
            'x-api-key': _key(env),
            'anthropic-version': '2023-06-01',
        },
    )
    text = ''.join(b.get('text', '') for b in r.get('content', []) if b.get('type') == 'text')
    return Completion(
        text=text,
        model_reported=r.get('model', ''),
        response_id=r.get('id', ''),
        usage=r.get('usage', {}) or {},
        latency_s=round(time.time() - t0, 2),
        stop_reason=r.get('stop_reason', ''),
        raw=r,
    )


def _call_openai_compatible(url, prompt, model, env, temperature, max_tokens, top_p=None,
                            effort=None, send_effort=False,
                            token_field='max_tokens'):
    """OpenAI-format chat completion.

    `send_effort` decides whether the reasoning budget is transmitted. It is
    NOT cosmetic. Verified 2026-09-18 against each vendor's own docs:
    OpenAI, xAI and DeepSeek all accept `reasoning_effort` on this endpoint,
    so a cross-vendor run CAN be aligned on a reasoning budget -- earlier
    versions of this file asserted the opposite and silently dropped the
    parameter, which would have recorded a pinned configuration that three
    of four models never received.

    When send_effort is False the parameter is not sent AND the caller is
    expected to record that fact, rather than letting the manifest claim a
    setting that did not reach the provider.
    """
    payload = {
        'model': model,
        'temperature': temperature,
        'messages': [{'role': 'user', 'content': prompt}],
    }
    # The output-length field is NOT the same across OpenAI-format providers.
    # OpenAI's current models reject `max_tokens` outright ("Unsupported
    # parameter") and require `max_completion_tokens`; xAI and DeepSeek still
    # take `max_tokens`. Verified against live calls 2026-09-18.
    payload[token_field] = max_tokens
    if top_p is not None:
        payload['top_p'] = top_p
    if send_effort and effort:
        payload['reasoning_effort'] = effort
    t0 = time.time()
    r = _post(
        url,
        payload,
        {'content-type': 'application/json', 'authorization': f'Bearer {_key(env)}'},
    )
    choice = (r.get('choices') or [{}])[0]
    return Completion(
        text=(choice.get('message') or {}).get('content') or '',
        model_reported=r.get('model', ''),
        response_id=r.get('id', ''),
        usage=r.get('usage', {}) or {},
        latency_s=round(time.time() - t0, 2),
        stop_reason=choice.get('finish_reason', ''),
        raw=r,
    )


def call_openai(prompt, model, env, temperature, max_tokens, top_p=None, effort=None):
    # reasoning_effort: low|medium|high|xhigh|max  (docs verified 2026-09-18)
    return _call_openai_compatible(
        'https://api.openai.com/v1/chat/completions',
        prompt, model, env, temperature, max_tokens, top_p,
        effort=effort, send_effort=True,
        token_field='max_completion_tokens')


def call_xai(prompt, model, env, temperature, max_tokens, top_p=None, effort=None):
    # reasoning_effort: low|medium|high|xhigh  (docs verified 2026-09-18)
    return _call_openai_compatible(
        'https://api.x.ai/v1/chat/completions',
        prompt, model, env, temperature, max_tokens, top_p,
        effort=effort, send_effort=True)


def call_deepseek(prompt, model, env, temperature, max_tokens, top_p=None, effort=None):
    # NOTE the path: DeepSeek's current docs use /chat/completions with NO
    # /v1 segment. The /v1 form was historically accepted and is no longer
    # documented; this file used it until 2026-09-18.
    # reasoning_effort: low|high|max, and thinking is ON by default.
    return _call_openai_compatible(
        'https://api.deepseek.com/chat/completions',
        prompt, model, env, temperature, max_tokens, top_p,
        effort=effort, send_effort=True)


def call_openrouter(prompt, model, env, temperature, max_tokens, top_p=None,
                    effort=None, provider_order=None):
    """One key, many providers -- convenient, but READ THIS FIRST.

    OpenRouter routes each request to whichever upstream provider it judges
    best and falls back automatically on failure. For a study measuring
    run-to-run variance that is a confound: two runs of "the same model" may
    be served by different backends, and you would be measuring the router.

    Pass provider_order (e.g. ['openai']) with allow_fallbacks disabled to pin
    a single upstream. Without it, do not use this for the variance study --
    use the provider's own API.
    """
    payload = {
        'model': model,
        'temperature': temperature,
        'max_tokens': max_tokens,
        'messages': [{'role': 'user', 'content': prompt}],
    }
    if top_p is not None:
        payload['top_p'] = top_p
    if provider_order:
        payload['provider'] = {'order': list(provider_order),
                               'allow_fallbacks': False}
    t0 = time.time()
    r = _post(
        'https://openrouter.ai/api/v1/chat/completions',
        payload,
        {'content-type': 'application/json',
         'authorization': f'Bearer {_key(env)}'},
    )
    choice = (r.get('choices') or [{}])[0]
    return Completion(
        text=(choice.get('message') or {}).get('content') or '',
        # `provider` is what actually served the request -- record it, it is
        # the whole reason this adapter is risky.
        model_reported=f"{r.get('model', '')} via {r.get('provider', '?')}",
        response_id=r.get('id', ''),
        usage=r.get('usage', {}) or {},
        latency_s=round(time.time() - t0, 2),
        stop_reason=choice.get('finish_reason', ''),
        raw=r,
    )


def call_google(prompt, model, env, temperature, max_tokens, top_p=None, effort=None):
    """Gemini generateContent.

    Google is the exception in this harness: as of 2026-09-18 the v1beta
    GenerationConfig reference documents no reasoning-budget field for this
    endpoint (the thinking control lives on the newer Interactions API).
    The effort argument is therefore NOT sent, and any run of a Google model
    must be reported as not aligned on reasoning budget with the others.
    Do not paper over this by leaving `effort` in the manifest unqualified.
    """
    gen = {'temperature': temperature, 'maxOutputTokens': max_tokens}
    if top_p is not None:
        gen['topP'] = top_p
    payload = {'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': gen}
    # The key goes in a HEADER, not the query string. Google accepts both, but
    # a key in the URL is echoed back inside every error message, so it lands
    # in console output, logs and pasted tracebacks. One 404 was enough to
    # leak a key that way; it does not happen twice.
    url = (f'https://generativelanguage.googleapis.com/v1beta/models/'
           f'{model}:generateContent')
    t0 = time.time()
    r = _post(url, payload, {'content-type': 'application/json',
                             'x-goog-api-key': _key(env)})
    cand = (r.get('candidates') or [{}])[0]
    parts = ((cand.get('content') or {}).get('parts') or [])
    return Completion(
        text=''.join(p.get('text', '') for p in parts),
        model_reported=r.get('modelVersion', model),
        response_id=r.get('responseId', ''),
        usage=r.get('usageMetadata', {}) or {},
        latency_s=round(time.time() - t0, 2),
        stop_reason=cand.get('finishReason', ''),
        raw=r,
    )


ADAPTERS = {
    'anthropic': call_anthropic,
    'openai': call_openai,
    'xai': call_xai,
    'deepseek': call_deepseek,
    'google': call_google,
    'openrouter': call_openrouter,
}


def call(provider, **kw):
    if provider not in ADAPTERS:
        raise ProviderError(
            f'unknown provider {provider!r}; known: {sorted(ADAPTERS)}')
    return ADAPTERS[provider](**kw)
