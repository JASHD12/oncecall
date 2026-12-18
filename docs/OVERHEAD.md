# Proxy overhead

Measured 2026-12-16 by `uv run oncecall overhead` on: Linux x86_64, Python 3.13.18, x86_64.
300 sequential calls per series after 20 warm-up calls, one
client session, Streamable HTTP on localhost, SQLite store on local disk. The
service is the simulated payments service in `keys` mode, which does no real work,
so the overhead is large relative to it; against a real API the service time
dominates. Numbers move between machines and runs; CI uploads its own run.

| series | median ms | p99 ms | max ms |
|---|---|---|---|
| direct to the service | 4.16 | 7.88 | 9.70 |
| through the proxy, new operation | 9.51 | 16.52 | 19.24 |
| through the proxy, replay | 2.73 | 4.96 | 62.64 |

Added median latency for a new operation: 5.35 ms (one extra HTTP hop, a claim, a write-ahead update and a settle in SQLite).
