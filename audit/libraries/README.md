# Adapters for audit round 4 (T054)

One file per library. Each defines `ADAPTER`, an object with the interface in
`src/oncecall/harness/adapters.py`. A library is installed only in a throwaway
virtual environment outside the repository, with the version pinned in
`libraries.toml`; nothing of it is vendored here.

    uv venv /tmp/env && VIRTUAL_ENV=/tmp/env uv pip install deduplex==0.1.0 -e .
    /tmp/env/bin/python -m oncecall.cli libraries --adapter audit/libraries/deduplex.py \
        --out audit/results/libraries.json --doc docs/LIBRARIES.md

Each adapter uses the library as its README says, once with its defaults and once with
the safest settings its documentation offers. Where an adapter moves the library's
clock instead of waiting (record expiry after 24 hours), it says so.
