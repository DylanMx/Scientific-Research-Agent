"""Offline audit of release observations, not a model re-run. Python 3.11+."""
import json, math, statistics as st, sys
from pathlib import Path as P
from recompute import recompute

def quantile(xs, q):
    a = sorted(xs)
    i = (len(a) - 1) * q
    k = math.floor(i)
    return a[k] + (i - k) * (a[math.ceil(i)] - a[k])

def stats(data):
    out = {}
    for n in [1, 2, 4, 8]:
        group = [g for g in data if g['n'] == n]
        rows = [r for g in group for r in g['rows']]
        if not (len(group) == 5 and len(rows) == 5 * n):
            raise ValueError('len(group) == 5 and len(rows) == 5 * n')
        success = sum((x.get('state') == 'SUCCEEDED' and x.get('outcome') == 'ANSWERED' and (not x.get('error')) for x in rows))
        out[str(n)] = dict(success=success, attempted=len(rows), sse=sum((x.get('sse') == 200 for x in rows)), throughput=success / sum((g['wall'] for g in group)), peak=max((g['peak'] for g in group)), **{key: [round(1000 * quantile([r[key] for r in rows if key in r], q), 4) for q in [0.5, 0.95]] for key in ['accept', 'first', 'queue', 'duration']})
    return out

def audit():
    p = P('evaluation/public')
    data = json.loads((p / 'observations.json').read_text())
    latency = stats(data['load'])
    retrieval = {}
    for k, v in data['retrieval'].items():
        if not len(v) == 20:
            raise ValueError('len(v) == 20')
        retrieval[k] = dict(recall=st.mean((x[0] for x in v)), mrr=st.mean((x[1] for x in v)), ndcg=st.mean((x[2] for x in v)))
    runs = {k: dict(success=sum(v), n=len(v)) for k, v in data['calibration'].items()}
    results = dict(poisson=recompute(), retrieval=retrieval, calibration=runs, load=latency)
    from precision import compare, verify_files
    audit_rows = []
    compare(results, json.loads((p / 'summary.json').read_text()), audit=audit_rows)
    verify_files()
    if len(sys.argv) > 1:
        P(sys.argv[1]).write_text(json.dumps(audit_rows, indent=1))
    return results
if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))