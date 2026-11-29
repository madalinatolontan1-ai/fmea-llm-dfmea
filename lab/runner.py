"""
Run one prompt N times against M models, writing immutable per-run artefacts.

    python -m lab.runner --exp v3_datasheet --models fable,opus,gpt,grok,gemini31 --n 8 --prompt prompt/prompt_template.txt

Design rules, each of which exists because of a way this kind of experiment
usually goes wrong:

1. IMMUTABLE. A run file is never overwritten. Re-running skips completed
   runs, so an interrupted batch resumes instead of silently reshuffling
   which sample is which.
2. PROVENANCE PER RUN. Model string the API echoed back, temperature,
   prompt SHA-256, timestamp, latency, token usage. Six months from now the
   only defence of a number is the record of how it was produced.
3. PROMPT HASH PINNED PER EXPERIMENT. If the prompt file changes mid-batch
   the runner refuses to continue into the same experiment directory. Half a
   batch on one prompt and half on another is not a variance measurement.
4. FAILURES ARE RECORDED, NOT DROPPED. A refused or truncated generation is
   an observation. Silently retrying until something parses is how you
   manufacture a clean result.
"""

import os
import sys
import json
import time
import hashlib
import argparse
import datetime
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from lab import providers  # noqa: E402

HARNESS_VERSION = '1.0.0'
ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_registry(path):
    """Minimal YAML reader for config/models.yaml -- avoids a PyYAML dependency."""
    import re
    text = pathlib.Path(path).read_text(encoding='utf-8')
    defaults, models, cur, section = {}, [], None, None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if re.match(r'^defaults:', line):
            section = 'defaults'; continue
        if re.match(r'^models:', line):
            section = 'models'; continue
        m = re.match(r'^\s*-\s*key:\s*(\S+)', line)
        if m:
            cur = {'key': m.group(1)}; models.append(cur); continue
        m = re.match(r'^\s+(\w+):\s*(.*?)\s*(?:#.*)?$', line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip().strip('"\'')
        if v in ('null', '~', ''):
            v = None
        elif re.fullmatch(r'-?\d+', v or ''):
            v = int(v)
        elif re.fullmatch(r'-?\d*\.\d+', v or ''):
            v = float(v)
        if section == 'defaults':
            defaults[k] = v
        elif cur is not None:
            cur[k] = v
    return defaults, {m['key']: m for m in models}


def _sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def _pin_prompt(exp_dir, prompt_text, prompt_path, sampling):
    """Write the experiment manifest, or verify nothing material has changed.

    The prompt is not the only thing that must stay fixed. Temperature,
    max_tokens and effort all change the output distribution, so a batch run
    half at max_tokens=16000 and half at 32000 is not one sample of one
    condition. All of it is pinned together.
    """
    manifest_path = exp_dir / 'experiment.json'
    digest = _sha(prompt_text)
    if manifest_path.exists():
        man = json.loads(manifest_path.read_text(encoding='utf-8'))
        problems = []
        if man.get('prompt_sha256') != digest:
            problems.append(f'  prompt   recorded {man.get("prompt_sha256","?")[:16]}... '
                            f'now {digest[:16]}...')
        for k, v in sampling.items():
            if man.get('sampling', {}).get(k) != v:
                problems.append(f'  {k:9s} recorded {man.get("sampling", {}).get(k)!r} '
                                f'now {v!r}')
        if problems:
            raise SystemExit(
                '\nREFUSING TO RUN.\n'
                f'Experiment {exp_dir.name!r} was started under different conditions:\n'
                + '\n'.join(problems) +
                '\nMixing conditions inside one experiment invalidates it.\n'
                'Use a new --exp name.\n')
        return man
    exp_dir.mkdir(parents=True, exist_ok=True)
    man = {
        'experiment': exp_dir.name,
        'created': _now(),
        'harness_version': HARNESS_VERSION,
        'prompt_path': str(prompt_path),
        'prompt_sha256': digest,
        'prompt_bytes': len(prompt_text.encode('utf-8')),
        'sampling': sampling,
    }
    manifest_path.write_text(json.dumps(man, indent=2), encoding='utf-8')
    (exp_dir / 'prompt.used.txt').write_text(prompt_text, encoding='utf-8')
    return man


def run_one(spec, defaults, prompt, out_md, out_meta, attempt_limit=3):
    temperature = spec.get('temperature', defaults.get('temperature', 1.0))
    max_tokens = spec.get('max_tokens', defaults.get('max_tokens', 32000))
    top_p = spec.get('top_p', defaults.get('top_p'))
    effort = spec.get('effort', defaults.get('effort'))

    last_err = None
    for attempt in range(1, attempt_limit + 1):
        try:
            comp = providers.call(
                spec['provider'],
                prompt=prompt, model=spec['model'], env=spec['env'],
                temperature=temperature, max_tokens=max_tokens, top_p=top_p,
                effort=effort,
            )
            truncated = providers.is_truncated(comp.stop_reason)
            meta = {
                'ok': True,
                'model_key': spec['key'],
                'provider': spec['provider'],
                'model_requested': spec['model'],
                'temperature': temperature,
                'max_tokens': max_tokens,
                'top_p': top_p,
                'effort': effort,
                'truncated': truncated,
                'attempts': attempt,
                'timestamp': _now(),
                'harness_version': HARNESS_VERSION,
                'output_bytes': len(comp.text.encode('utf-8')),
                **comp.to_dict(),
            }
            meta.pop('text', None)
            out_md.write_text(comp.text, encoding='utf-8')
            out_meta.write_text(json.dumps(meta, indent=2), encoding='utf-8')
            if truncated:
                return True, (f'{comp.latency_s}s {len(comp.text)}b  '
                              f'** TRUNCATED -- incomplete table, will be '
                              f'EXCLUDED from statistics **')
            return True, f'{comp.latency_s}s {len(comp.text)}b'
        except providers.ProviderError as e:
            last_err = str(e)
            if attempt < attempt_limit:
                time.sleep(2 ** attempt)

    # Record the failure rather than dropping the sample.
    out_meta.write_text(json.dumps({
        'ok': False, 'model_key': spec['key'], 'provider': spec['provider'],
        'model_requested': spec['model'], 'timestamp': _now(),
        'attempts': attempt_limit, 'error': last_err,
        'harness_version': HARNESS_VERSION,
    }, indent=2), encoding='utf-8')
    return False, (last_err or 'unknown error')[:160]


def main():
    ap = argparse.ArgumentParser(description='Run an FMEA prompt N times across models.')
    ap.add_argument('--exp', required=True, help='experiment name (directory under runs/)')
    ap.add_argument('--models', required=True, help='comma-separated keys from config/models.yaml')
    ap.add_argument('--n', type=int, default=20, help='runs per model')
    ap.add_argument('--prompt', default=str(ROOT / 'prompt.txt'))
    ap.add_argument('--registry', default=str(ROOT / 'config' / 'models.yaml'))
    ap.add_argument('--start', type=int, default=1, help='first run index')
    ap.add_argument('--dry-run', action='store_true', help='show the plan, call nothing')
    ap.add_argument('--max-tokens', type=int,
                    help='override max_tokens (thinking + answer combined)')
    ap.add_argument('--effort', choices=['low', 'medium', 'high', 'xhigh', 'max'],
                    help='Anthropic adaptive-thinking effort; ignored by other providers')
    args = ap.parse_args()

    prompt_path = pathlib.Path(args.prompt)
    if not prompt_path.exists():
        raise SystemExit(f'prompt file not found: {prompt_path}')
    prompt = prompt_path.read_text(encoding='utf-8')

    defaults, registry = _load_registry(args.registry)
    if args.max_tokens:
        defaults['max_tokens'] = args.max_tokens
    if args.effort:
        defaults['effort'] = args.effort
    keys = [k.strip() for k in args.models.split(',') if k.strip()]
    unknown = [k for k in keys if k not in registry]
    if unknown:
        raise SystemExit(f'unknown model keys {unknown}; known: {sorted(registry)}')

    exp_dir = ROOT / 'runs' / args.exp
    sampling = {k: defaults.get(k) for k in ('temperature', 'max_tokens', 'top_p', 'effort')}
    man = _pin_prompt(exp_dir, prompt, prompt_path, sampling)
    print(f'experiment : {args.exp}')
    print(f'prompt     : {prompt_path.name}  sha256 {man["prompt_sha256"][:16]}...  '
          f'{man["prompt_bytes"]} bytes')
    print(f'models     : {", ".join(keys)}')
    print(f'runs/model : {args.n}   temperature {defaults.get("temperature")}   '
          f'max_tokens {defaults.get("max_tokens")}   effort {defaults.get("effort")}\n')

    if args.dry_run:
        for k in keys:
            print(f'  {k:10s} -> {registry[k]["provider"]}/{registry[k]["model"]}')
        # Volume estimate. Deliberately reported in tokens, not currency:
        # published prices change and differ per provider, so multiply these
        # by the current rate yourself rather than trusting a number baked
        # into a script months ago.
        calls = len(keys) * args.n
        in_tok = max(1, man['prompt_bytes'] // 4)
        out_tok = defaults.get('max_tokens', 16000)
        print(f'\n  calls              : {calls}  ({len(keys)} models x {args.n} runs)')
        print(f'  input tokens/call  : ~{in_tok:,}')
        print(f'  output tokens/call : up to {out_tok:,} (cap; a 36-row FMEA is far less)')
        print(f'  total input        : ~{calls * in_tok:,}')
        print(f'  total output       : up to {calls * out_tok:,}')
        print('\n  Multiply by each provider\'s current published rate. Runs are')
        print('  resumable, so start with --n 3, look at the scored output, then')
        print('  re-run with --n 20 to add the rest.')
        return

    totals = {}
    for k in keys:
        spec = registry[k]
        mdir = exp_dir / k
        mdir.mkdir(parents=True, exist_ok=True)
        done = failed = skipped = 0
        for i in range(args.start, args.start + args.n):
            out_md = mdir / f'run_{i:03d}.md'
            out_meta = mdir / f'run_{i:03d}.meta.json'
            if out_md.exists() and out_meta.exists():
                skipped += 1
                continue
            ok, note = run_one(spec, defaults, prompt, out_md, out_meta)
            done += ok
            failed += (not ok)
            flag = 'ok ' if ok else 'ERR'
            print(f'  {k:10s} run {i:03d}  {flag}  {note}')
        trunc = sum(1 for f in mdir.glob('run_*.meta.json')
                    if json.loads(f.read_text(encoding='utf-8')).get('truncated'))
        if trunc:
            print(f'  {k:10s} !! {trunc} run(s) TRUNCATED. Raise --max-tokens '
                  f'or lower --effort, use a NEW --exp name, and re-run.')
        totals[k] = (done, failed, skipped)
        print(f'  {k:10s} -> {done} new, {failed} failed, {skipped} already present\n')

    print('summary')
    for k, (d, f, s) in totals.items():
        print(f'  {k:10s} new={d} failed={f} skipped={s}')
    print(f'\nnext: python -m lab.score --exp {args.exp}')


if __name__ == '__main__':
    main()
