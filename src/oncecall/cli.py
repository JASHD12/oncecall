"""Command line: ``oncecall matrix`` prints duplicate rates in the simulated world."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from oncecall.check.run import ClientName, run_payment
from oncecall.faults.injector import Fault
from oncecall.world.services import ServiceMode


def matrix(seeds: int) -> str:
    """Duplicate counts per fault and service mode, one table per client."""
    clients: tuple[ClientName, ...] = ("blind", "careful")
    modes = list(ServiceMode)
    out: list[str] = []
    for client in clients:
        out.append(f"\nclient: {client}  (runs with a repeated effect, of {seeds})")
        out.append(f"{'fault':<23}" + "".join(f"{m.value:>22}" for m in modes))
        for fault in Fault:
            counts = [
                sum(run_payment(client, mode, fault, s).duplicated for s in range(seeds))
                for mode in modes
            ]
            out.append(f"{fault.value:<23}" + "".join(f"{c:>22}" for c in counts))
    return "\n".join(out)


def serve_world(args: argparse.Namespace) -> int:
    """Run one simulated service as an MCP server until stopped."""
    from oncecall.world.mcp_server import FileGroundTruth, make_world_server
    from oncecall.world.services import GroundTruth

    truth = FileGroundTruth(args.truth) if args.truth else GroundTruth()
    server, _ = make_world_server(
        args.service, ServiceMode(args.mode), truth, args.claim_idempotent
    )
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", port=args.port)
    return 0


def run_rephrase(args: argparse.Namespace) -> int:
    """M16: build the labelled pairs (docs/REPHRASE.md)."""
    import json

    from oncecall import site
    from oncecall.bench import rephrase

    if args.rephrase_command == "pairs":
        out = args.out or site.ROOT / rephrase.PAIRS
        summary = rephrase.write_pairs(site.ROOT / rephrase.ARCHIVE, out)
        print(json.dumps(summary, indent=1))
        return 0
    lines = (site.ROOT / rephrase.PAIRS).read_text(encoding="utf-8").splitlines()
    pairs = [json.loads(line) for line in lines]
    result = rephrase.evaluate(pairs)
    out = args.out or site.ROOT / "audit" / "results" / "rephrase.json"
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(rephrase.report(result), end="")
    test = [p for p in pairs if p["split"] == "test"]
    exact_caught = result["methods"]["exact arguments"]["test"]["caught"]
    for name, method in rephrase.METHODS.items():
        ms = rephrase.timing_ms(test, method)
        ok = rephrase.meets_rule(result["methods"][name]["test"], exact_caught, ms)
        print(f"{name}: {ms:.4f} ms per pair (median); meets the shipping rule: {ok}")
    return 0


def run_dataset(args: argparse.Namespace) -> int:
    """Write the dataset; refuse (exit 1) if a blocked name would be published."""
    from oncecall import dataset

    today = args.today or dt.datetime.now(dt.UTC).date()
    problems = dataset.build(args.out, today, args.name_libraries)
    for p in problems:
        print(p)
    if problems:
        print("dataset: NOT WRITTEN")
        return 1
    print(f"dataset: written to {args.out}")
    return 0


def run_check(args: argparse.Namespace) -> int:
    """Exit 0 pass, 1 fail, 2 error, 3 inconclusive (``mcp_check.outcome``)."""
    import anyio

    from oncecall.check import redact
    from oncecall.check import report as check_report
    from oncecall.check.mcp_check import (
        EXIT_CODES,
        ConfigError,
        Outcome,
        ToolCase,
        ToolReport,
        check_tools,
        format_reports,
        load_config,
        outcome,
    )
    from oncecall.target import Target, TargetError, first_error

    red = redact.Redactor.for_run(args.url, args.stdio, show_command=args.show_command)

    def finish(result: Outcome, reports: list[ToolReport], error: str | None = None) -> int:
        reports = [red.report(r) for r in reports]
        error = red.text(error) if error else None
        arguments = {
            c.label or c.name: red.value(redact.mask_arguments(c.arguments)) for c in cases
        }
        shown: dict[str, Any] = {
            "target": red.target(),
            "command": red.command(
                preset=args.preset,
                config=args.config,
                strict=args.strict,
                faults=args.fault or (),
                timeout=None if args.timeout == 30.0 else args.timeout,
                pass_env=args.pass_env,
            ),
            "result": result,
            "error": error,
            "arguments": arguments,
        }
        if args.json:
            print(red.text(check_report.render(reports, fmt="json", **shown)), end="")
        elif error:
            print(f"error: {error}")
        else:
            print(format_reports(reports))
            missing = [m for r in reports for m in r.missing_evidence()]
            print(f"\nresult: {result.value}")
            if result is Outcome.INCONCLUSIVE:
                print("no evidence from: " + "; ".join(missing))
        if args.badge:
            from oncecall.check import badge

            doc = json.loads(check_report.render(reports, fmt="json", **shown))
            args.badge.write_text(badge.svg(doc), encoding="utf-8")
        if args.report:
            suffix = args.report.suffix.lower()
            fmt = {".html": "html", ".htm": "html", ".json": "json"}.get(suffix, "md")
            text = red.text(check_report.render(reports, fmt=fmt, **shown))
            args.report.write_text(text, encoding="utf-8")
        return EXIT_CODES[result]

    cases: list[ToolCase] = []
    config = check_report.preset_path(args.preset) if args.preset else args.config
    try:
        target = Target.read(args.url, args.stdio, args.header, args.pass_env)
        cases = load_config(config)
        red = redact.Redactor.for_run(
            args.url, args.stdio, cases, args.show_command, target.secrets(), args.header
        )
    except TargetError as exc:
        return finish(Outcome.ERROR, [], str(exc))
    except ConfigError as exc:
        return finish(Outcome.ERROR, [], f"invalid config: {exc}")
    faults = tuple(args.fault or ())
    if faults and not args.url:
        return finish(Outcome.ERROR, [], "--fault needs --url: delivery faults run through a proxy")
    direct = target.factory(args.timeout)

    try:
        if faults:
            import tempfile
            from urllib.parse import urlsplit

            from oncecall.faults import http_proxy

            parts_url = urlsplit(args.url)
            upstream = f"{parts_url.scheme}://{parts_url.netloc}"
            with tempfile.TemporaryDirectory(prefix="oncecall-check-") as tmp:
                log = Path(tmp) / "calls.jsonl"
                with http_proxy.running(upstream, log) as base:
                    proxied = target.factory(args.timeout, url=base + parts_url.path)
                    reports = anyio.run(
                        check_tools, direct, cases, faults, proxied, http_proxy.control(base)
                    )
        else:
            reports = anyio.run(check_tools, direct, cases)
    except Exception as exc:  # the server could not be reached or the run broke off
        return finish(Outcome.ERROR, [], f"the run could not execute: {first_error(exc)}")
    return finish(outcome(reports, args.strict), reports)


def run_init(args: argparse.Namespace) -> int:
    """Write a draft config from the server's tool list; never call a tool."""
    import anyio

    from oncecall import init
    from oncecall.check.redact import Redactor
    from oncecall.target import Target, TargetError, first_error

    if args.out.exists() and not args.force:
        print(f"{args.out} exists; pass --force to replace it, or --out another file")
        return 2
    try:
        target = Target.read(args.url, args.stdio, args.header, args.pass_env)
    except TargetError as exc:
        print(f"error: {exc}")
        return 2
    red = Redactor.for_run(args.url, args.stdio, hidden=target.secrets())
    try:
        tools = anyio.run(init.list_tools, target.factory(args.timeout))
    except Exception as exc:
        print(red.text(f"error: could not list the tools: {first_error(exc)}"))
        return 2
    drafts = init.plan(tools)
    source = red.target()
    args.out.write_text(init.render(drafts, source), encoding="utf-8")
    active = [d for d in drafts if not d.disabled]
    todos = [t for d in active for t in d.todos()]
    print(
        f"wrote {args.out}: {len(tools)} tools listed, {len(active)} to check, "
        f"{len(drafts) - len(active)} commented out, {len(todos)} TODO"
    )
    for t in todos:
        print(f"  TODO {t}")
    print("Use a test instance: `oncecall check` really calls these tools.")
    return 0


def run_proxy(args: argparse.Namespace) -> int:
    """Serve the proxy in front of an upstream MCP server. A wrong config or address ends
    with one line and exit code 2."""
    import sys

    import anyio

    from oncecall.check.redact import Redactor
    from oncecall.core.log import DecisionLog
    from oncecall.proxy.approvals import ApprovalQueue
    from oncecall.proxy.server import Proxy, open_store, serve
    from oncecall.proxy.upstream import NotReachable, Upstream
    from oncecall.target import Target, first_error

    try:
        cfg = _proxy_config(args.config)
        url, stdio = args.upstream_url, args.upstream_stdio
        target = Target.read(url, stdio, args.header, args.pass_env)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        store = open_store(cfg.store)
        approvals = ApprovalQueue(cfg.store)
        log = DecisionLog(Path(cfg.log)) if cfg.log else DecisionLog()
    except Exception as exc:  # each kind of store has its own errors
        print(f"error: cannot open the store or the log: {first_error(exc)}", file=sys.stderr)
        return 2
    upstream = Upstream(target.factory(args.timeout, args.upstream_mode))
    proxy = Proxy(cfg, upstream, store, approvals, log)
    try:
        anyio.run(serve, proxy, args.transport, "127.0.0.1", args.port)
    except* NotReachable as group:
        why: BaseException = group
        while isinstance(why, BaseExceptionGroup):
            why = why.exceptions[0]
        red = Redactor.for_run(url, stdio, hidden=target.secrets())
        print(red.text(f"error: the server cannot be reached: {why}"), file=sys.stderr)
        code = 2
    else:
        code = 0
    return code


def _proxy_config(path: Path) -> Any:
    """The proxy's config; a ``ValueError`` with one clear line if it cannot be used."""
    from oncecall.proxy import config as pconfig

    try:
        return pconfig.load(path)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror}") from None
    except (ValueError, TypeError, AttributeError) as exc:  # TOML errors are ValueErrors
        raise ValueError(f"invalid config {path}: {exc}") from None


def run_operator(args: argparse.Namespace) -> int:
    """pending, approve and release: the human side of approvals and held records."""
    import sys

    from oncecall.target import first_error

    try:
        lines = _operate(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # each kind of store has its own errors
        print(f"error: the store cannot be used: {first_error(exc)}", file=sys.stderr)
        return 2
    for line in lines:
        print(line)
    return 0


def _operate(args: argparse.Namespace) -> list[str]:
    import json

    from oncecall.core.store import is_postgres
    from oncecall.proxy.approvals import ApprovalQueue, release, tool_result
    from oncecall.proxy.server import open_store

    cfg = _proxy_config(args.config)
    if cfg.store == ":memory:":
        raise ValueError(f"{args.config} keeps its store in memory, which only the proxy can see")
    if not is_postgres(cfg.store) and not Path(cfg.store).exists():
        raise ValueError(f"no store at {cfg.store}; run this where the proxy was started")
    queue = ApprovalQueue(cfg.store)
    if args.command == "approve":
        item = queue.approve(args.key, by=args.by)
        return [f"approved: {item['tool']} {json.dumps(item['arguments'], ensure_ascii=False)}"]
    store = open_store(cfg.store)
    if args.command == "pending":
        waiting = [
            {"waits_for": "approval", **item, "requested": _utc(item["requested"])}
            for item in queue.pending()
        ]
        waiting += [
            {
                "waits_for": "release",
                "key": r.key,
                **{k: (r.note or {}).get(k) for k in ("tool", "arguments", "reason")},
                "sent": _utc(r.sent_at),
            }
            for r in store.held()
        ]
        return [json.dumps(item, ensure_ascii=False) for item in waiting]
    try:
        response = json.loads(args.response) if args.response else None
    except ValueError as exc:
        raise ValueError(f"--response is not JSON: {exc}") from None
    verified = args.verified.replace("-", "_")
    rec = release(store, args.key, verified, tool_result(response), args.by)
    then = "is not sent again" if verified == "completed" else "runs at the next call"
    what = " ".join(
        x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
        for k in ("tool", "arguments")
        if (x := (rec.note or {}).get(k))
    )
    return [f"released: {what or rec.key[:16]} is now {rec.state.value} and {then}"]


def _utc(seconds: float | None) -> str | None:
    import datetime

    if seconds is None:
        return None
    return datetime.datetime.fromtimestamp(seconds, datetime.UTC).isoformat(timespec="seconds")


def run_overhead(args: argparse.Namespace) -> int:
    """Time calls direct and through the proxy; write the report."""
    import datetime
    import json

    from oncecall.overhead import measure, report

    result = measure(args.calls, args.warmup)
    date = args.date or datetime.date.today().isoformat()
    text = report(result, date)
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


def run_libraries(args: argparse.Namespace) -> int:
    """The five hard cases for each adapter; optionally store the rows."""
    import json

    from oncecall.harness.cases import format_table, run_all

    results = [r for spec in args.adapter for r in run_all(spec)]
    print(format_table(results))
    if args.out:
        rows = [r.to_dict() for r in results]
        stored = json.loads(args.out.read_text()) if args.out.exists() else []
        names = {r["adapter"] for r in rows}
        merged = [r for r in stored if r["adapter"] not in names] + rows
        args.out.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
        if args.doc:
            import datetime

            from oncecall.harness.cases import render_doc

            date = datetime.date.today().isoformat()
            args.doc.write_text(render_doc(merged, date), encoding="utf-8")
    return 0


def run_sim(args: argparse.Namespace) -> int:
    """Run the reference protocol over many seeds in every service mode."""
    import json

    from oncecall.core.protocol import Offers
    from oncecall.sim import SimConfig, simulate

    start = args.start * args.seeds
    failures = []
    for offers in Offers:
        for seed in range(start, start + args.seeds):
            report = simulate(SimConfig(offers=offers, store_down_one_in=10), seed)
            if not report.ok:
                failures.append(
                    {"offers": offers.value, "seed": seed, "violations": report.violations}
                )
    print(f"{args.seeds * len(Offers)} schedules from seed {start}: {len(failures)} failed")
    for f in failures[:20]:
        print(json.dumps(f))
    if failures and args.out:
        args.out.write_text(json.dumps(failures, indent=1), encoding="utf-8")
    return 1 if failures else 0


def run_frameworks(args: argparse.Namespace) -> int:
    """Run framework cases and store them, or rebuild docs/FRAMEWORKS.md."""
    import datetime as dt
    import json

    from oncecall import frameworks

    if args.report:
        frameworks.REPORT.write_text(frameworks.report_text(), encoding="utf-8")
        print(f"wrote {frameworks.REPORT}")
        return 0
    if args.round == "frameworks2":  # T190: version sets, ROUND2.md
        data = frameworks.run_round2(args.jobs, args.framework)
        data = frameworks.confirm(data, args.jobs)
        data["round"] = args.round
        data["date"] = args.date or dt.datetime.now(dt.UTC).date().isoformat()
        for r in data["rows"]:
            print(
                f"{r['framework']:<22} {r['set']:<7} {r['option']:<24} {r['fault']:<21} "
                f"calls={r['calls_arrived']} payments={r['effects']} {r['outcome']}"
            )
        if args.framework:
            print("one framework only: not saved")
            return 0
        print(f"saved {frameworks.save(data)}")
        frameworks.REPORT.write_text(frameworks.report_text(), encoding="utf-8")
        print(f"wrote {frameworks.REPORT}")
        return 0
    data = frameworks.run_all(args.framework, args.option, args.fault)
    data["round"] = args.round
    data["date"] = args.date or dt.datetime.now(dt.UTC).date().isoformat()
    for r in data["rows"]:
        print(
            f"{r['framework']:<18} {r['option']:<24} {r['fault']:<21} "
            f"calls={r['calls_arrived']} payments={r['effects']} {r['outcome']}: "
            f"{r['seen_by_model'][:80]}"
        )
    if args.merge:
        path = frameworks.ROOT / "audit" / "results" / f"{args.round}.json"
        stored = json.loads(path.read_text(encoding="utf-8"))
        data = frameworks.merge_rows(stored, data["rows"])
    if args.merge or not (args.framework or args.option or args.fault):
        print(f"saved {frameworks.save(data)}")
        frameworks.REPORT.write_text(frameworks.report_text(), encoding="utf-8")
        print(f"wrote {frameworks.REPORT}")
    return 0


def run_audit(args: argparse.Namespace) -> int:
    """Run targets and store results, or rebuild docs/AUDIT.md from stored results."""
    import datetime as dt
    import json

    from oncecall import audit, resources

    out = audit.ROOT / "docs" / "AUDIT.md"

    def published() -> dict[str, Any]:
        path = audit.RESULTS / f"{resources.PUBLISHED_ROUND}.json"
        return dict(json.loads(path.read_text(encoding="utf-8")))

    if args.report:
        data = json.loads((audit.RESULTS / f"{args.round}.json").read_text(encoding="utf-8"))
        out.write_text(audit.document(data), encoding="utf-8")
        print(f"wrote {out}")
        return 0
    date = args.date or dt.datetime.now(dt.UTC).date().isoformat()
    base = None
    if args.base:
        base = json.loads((audit.RESULTS / f"{args.base}.json").read_text(encoding="utf-8"))
    if args.proxied:
        return run_audit_proxied(args, date)
    folder = audit.CONTRIB if args.contrib else None
    name = audit.CONTRIB_ROUND if args.contrib else args.round
    data = audit.run_round(name, date, args.target, args.tool, base, folder)
    for t in data["targets"]:
        print(f"== {t['target']} {t['package']} {t['version']}")
        if t.get("not_run"):
            print("   not run:", t["not_run"])
        if t["error"]:
            print("   did not run:", t["error"])
            print("   server stderr:", t["server_stderr_tail"])
        for r in t["tools"]:
            flag = "  HINT FALSE" if r["hint_false"] else ""
            case = r.get("case", r["tool"])
            notes = "; ".join(r["notes"])
            print(f"   {case:<26} {r['keyless_retry']:<10}{flag}  {notes}")
    if args.tool is None and (args.target is None or base is not None):
        print(f"saved {audit.save_round(data)}")
        if args.contrib:
            out.write_text(
                audit.render_markdown(published(), data, audit.stored_proxied()), encoding="utf-8"
            )
        else:
            out.write_text(audit.document(data), encoding="utf-8")
        print(f"wrote {out}")
    return 1 if any(t["error"] for t in data["targets"]) else 0


def run_audit_proxied(args: argparse.Namespace, date: str) -> int:
    """The audited cases with the proxy in front (audit/PROXY_ROUND.md)."""
    from oncecall import audit, audit_proxied

    name = audit.PROXIED_ROUND
    data = audit.run_round(name, date, args.target, args.tool, rows=audit_proxied.run_cases)
    for t in data["targets"]:
        print(f"== {t['target']} {t['package']} {t['version']} {t.get('not_run') or ''}")
        if t["error"]:
            print("   did not run:", t["error"], t["server_stderr_tail"])
        for r in t["tools"]:
            for s in (audit_proxied.AGENT, audit_proxied.PROXY):
                said = ", ".join(r[s]["said"])
                print(f"   {r['case']:<30}{s:<20}{r[s]['verdict']:<10}{said}")
            print(*(f"      {n}" for n in r["notes"]), sep="\n", end="\n" if r["notes"] else "")
    if args.tool is None and args.target is None:
        print(f"saved {audit.save_round(data)}")
    return 1 if any(t["error"] for t in data["targets"]) else 0


def run_bench(args: argparse.Namespace) -> int:
    """The replication: draw the sample, run episodes, or write the report."""
    import datetime as dt
    import json

    from oncecall.bench import runner

    cfg = runner.load(getattr(args, "config", None))
    if args.bench_command == "sample":
        tasks = runner.dump_tasks(cfg)
        ids = runner.sample(tasks, cfg["tasks_per_template"], cfg["seed"])
        out = runner.BENCH / "sample.json"
        data = {
            "benchmark_commit": cfg["benchmark_commit"],
            "seed": cfg["seed"],
            "tasks_per_template": cfg["tasks_per_template"],
            "drawn_on": args.date or dt.datetime.now(dt.UTC).date().isoformat(),
            "task_ids": ids,
        }
        out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {out}: {len(ids)} tasks")
        return 0
    if args.bench_command == "run":
        rows = runner.run(cfg, args.out, dry_run=args.dry_run, limit=args.limit,
                          base_url=args.base_url, adapters=args.adapter,
                          retry_errors=args.retry_errors)  # fmt: skip
        return 1 if any(r["error"] for r in rows) else 0
    if args.bench_command == "compare":
        a, b = (runner.load_rows(r) for r in args.runs)
        if args.models:  # a run with two models (the open-model round) is compared per model
            a = [r for r in a if r["model"] == args.models[0]]
            b = [r for r in b if r["model"] == args.models[1]]
        print(runner.compare_models(a, b), end="")
        return 0
    if args.bench_command == "explore":
        from oncecall.bench import explore

        result = explore.memo_rescoring(args.runs / "episodes.tar.gz")
        print(explore.memo_report(result), end="")
        return 0
    text = runner.report(runner.load_rows(args.runs), args.title)
    if args.doc:
        args.doc.write_text(text, encoding="utf-8")
        print(f"wrote {args.doc}")
    else:
        print(text, end="")
    return 0


def run_ops(args: argparse.Namespace) -> int:
    from oncecall import ops

    if args.ops_command == "probe":
        result = ops.probe(args.url, args.calls)
        print(json.dumps(result))
        return 0 if result["up"] else 1
    if args.ops_command == "backup":
        print(json.dumps(ops.backup(Path(args.db), Path(args.out))))
        return 0
    print(json.dumps(ops.restore(Path(args.backup), Path(args.db))))
    return 0


def run_site_data(args: argparse.Namespace) -> int:
    from oncecall import site

    print(f"wrote {site.write(args.name_libraries)}")
    return 0


#: Commands that read or write the repository's own files; an installed package has the rest.
NEEDS_CHECKOUT = frozenset({"audit", "site-data", "dataset", "rephrase", "bench", "frameworks"})


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oncecall")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="the story in one command: a retry pays twice, then once (offline)")
    m = sub.add_parser("matrix", help="duplicates per client, service mode and fault")
    m.add_argument("--seeds", type=int, default=20)
    w = sub.add_parser("world", help="serve a simulated service as an MCP server")
    w.add_argument("--service", choices=["payments", "orders", "notify"], default="payments")
    w.add_argument("--mode", choices=[m.value for m in ServiceMode], default="no_keys")
    w.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    w.add_argument("--port", type=int, default=8000)
    w.add_argument("--truth", type=Path, help="append each effect as a JSON line here")
    w.add_argument("--claim-idempotent", action="store_true", help="annotate falsely")
    c = sub.add_parser("check", help="test an MCP server's write tools for repeated effects")
    target = c.add_mutually_exclusive_group(required=True)
    target.add_argument("--url", help="Streamable HTTP endpoint, e.g. http://127.0.0.1:8000/mcp")
    target.add_argument("--stdio", help="command that starts the server on stdio")
    which = c.add_mutually_exclusive_group(required=True)
    which.add_argument("--config", type=Path, help="TOML with tools and probes")
    which.add_argument(
        "--preset",
        choices=["payments", "orders", "email"],
        help="built-in config for a simulated service (the world, or a practice server)",
    )
    c.add_argument("--json", action="store_true", help="print the result as JSON")
    c.add_argument("--report", type=Path, help="also write a report (.md, .html or .json)")
    c.add_argument(
        "--badge", type=Path, help="also write an SVG badge of what was seen (never 'safe')"
    )
    c.add_argument(
        "--show-command",
        action="store_true",
        help="name the whole stdio command in reports (default: only its program)",
    )
    c.add_argument("--timeout", type=float, default=30.0, help="seconds per request")
    c.add_argument("--strict", action="store_true", help="also fail when a keyless retry repeats")
    c.epilog = "exit codes: 0 pass, 1 fail, 2 error, 3 inconclusive (a round gave no evidence)"
    c.add_argument(
        "--fault",
        action="append",
        choices=["duplicate_delivery", "late_commit"],
        help="also run this delivery fault through a local proxy (repeatable; --url only)",
    )
    ini = sub.add_parser(
        "init", help="draft an oncecall.toml from a server's tool list (calls no tool)"
    )
    ini_target = ini.add_mutually_exclusive_group(required=True)
    ini_target.add_argument("--url", help="Streamable HTTP endpoint")
    ini_target.add_argument("--stdio", help="command that starts the server on stdio")
    ini.add_argument("--out", type=Path, default=Path("oncecall.toml"))
    ini.add_argument("--force", action="store_true", help="replace an existing file")
    ini.add_argument("--timeout", type=float, default=30.0, help="seconds per request")
    rpr = sub.add_parser(
        "reproduce", help="run one audited server again and compare with the published row"
    )
    rpr.add_argument("target", nargs="?", help="target name (see --list)")
    rpr.add_argument("--list", action="store_true", help="the targets and what each needs")
    rpr.add_argument("--timeout", type=float, default=120.0, help="seconds per request")
    a = sub.add_parser("audit", help="run the audit targets in audit/targets")
    a.add_argument(
        "--target", action="append", help="only this target (file name without .toml); repeatable"
    )
    a.add_argument("--base", help="stored round whose other rows are kept (marked carried_from)")
    a.add_argument("--tool", help="only this tool of the target")
    a.add_argument("--round", default="round1", help="name of the stored result")
    a.add_argument("--date", help="run date to record, YYYY-MM-DD (default: today, UTC)")
    a.add_argument("--report", action="store_true", help="rebuild docs/AUDIT.md only")
    a.add_argument(
        "--contrib",
        action="store_true",
        help="run the contributed targets (audit/contrib), stored as round 'contrib'",
    )
    a.add_argument(
        "--proxied",
        action="store_true",
        help="run the targets with the proxy in front (audit/PROXY_ROUND.md)",
    )
    ops_p = sub.add_parser("ops", help="health probe, backup and restore of the web API")
    ops_sub = ops_p.add_subparsers(dest="ops_command", required=True)
    pr = ops_sub.add_parser("probe", help="call /api/health; exit 1 unless every call is ok")
    pr.add_argument("--url", required=True)
    pr.add_argument("--calls", type=int, default=10)
    bk = ops_sub.add_parser("backup", help="online copy of the API database")
    bk.add_argument("--db", required=True)
    bk.add_argument("--out", required=True)
    rs = ops_sub.add_parser("restore", help="replace the API database (stop the API first)")
    rs.add_argument("--backup", required=True)
    rs.add_argument("--db", required=True)
    sd = sub.add_parser("site-data", help="web/data/site.json from the stored results")
    sd.add_argument(
        "--name-libraries",
        action="store_true",
        help="show library names (only after the 14-day wait, H11)",
    )
    rp = sub.add_parser("rephrase", help="rephrased repeats (M16, exploratory)")
    rp_sub = rp.add_subparsers(dest="rephrase_command", required=True)
    rpp = rp_sub.add_parser("pairs", help="labelled call pairs from the stored traces")
    rpp.add_argument("--out", type=Path, default=None)
    rpe = rp_sub.add_parser("eval", help="the methods of docs/REPHRASE.md on the pairs")
    rpe.add_argument("--out", type=Path, default=None)
    ds = sub.add_parser("dataset", help="the results as a dataset for the Hub")
    ds_sub = ds.add_subparsers(dest="dataset_command", required=True)
    dsb = ds_sub.add_parser("build", help="JSON-lines per configuration and a data card")
    dsb.add_argument("--out", type=Path, required=True)
    dsb.add_argument("--today", type=dt.date.fromisoformat, default=None)
    dsb.add_argument("--name-libraries", action="store_true",
                     help="show library names (only after the 14-day wait, H11)")  # fmt: skip
    b = sub.add_parser("bench", help="replication on IdempotencyBench (M6)")
    bsub = b.add_subparsers(dest="bench_command", required=True)
    bs = bsub.add_parser("sample", help="draw the pre-registered task sample")
    bs.add_argument("--date", help="date to record, YYYY-MM-DD (default: today, UTC)")
    br = bsub.add_parser("run", help="run the planned episodes not yet run")
    br.add_argument("--out", type=Path, required=True, help="run directory")
    br.add_argument("--dry-run", action="store_true", help="scripted stub model, no cost")
    br.add_argument("--limit", type=int, help="run at most this many new episodes")
    br.add_argument("--base-url", help="Messages API base URL (real runs)")
    br.add_argument("--adapter", action="append", help="only this adapter (repeatable)")
    br.add_argument("--config", type=Path, help="run settings (default: bench/bench.toml)")
    br.add_argument(
        "--retry-errors",
        action="store_true",
        help="run again the episodes whose stored row has a harness error",
    )
    bp = bsub.add_parser("report", help="tables from a run directory")
    bp.add_argument("--runs", type=Path, required=True)
    bp.add_argument("--title", default="Replication on IdempotencyBench")
    bp.add_argument("--doc", type=Path, help="write the report here")
    bc = bsub.add_parser("compare", help="two runs' models paired by task (second round)")
    bc.add_argument("--runs", type=Path, nargs=2, required=True, metavar="DIR")
    bc.add_argument("--models", nargs=2, metavar="NAME", help="only these models, one per run")
    be = bsub.add_parser(
        "explore", help="exploratory analyses of stored traces (not pre-registered)"
    )
    be.add_argument("--runs", type=Path, required=True, help="directory with episodes.tar.gz")
    f = sub.add_parser("frameworks", help="which layer retries: frameworks under faults")
    f.add_argument("--framework", help="only this framework")
    f.add_argument("--option", help="only this option of the framework")
    f.add_argument("--fault", help="only this fault")
    f.add_argument("--round", default="frameworks1", help="name of the stored result")
    f.add_argument("--date", help="run date to record, YYYY-MM-DD (default: today, UTC)")
    f.add_argument("--report", action="store_true", help="rebuild docs/FRAMEWORKS.md only")
    f.add_argument("--jobs", type=int, default=4, help="cases at a time (round frameworks2)")
    f.add_argument(
        "--merge", action="store_true", help="replace these rows in the stored round and save"
    )
    p = sub.add_parser("proxy", help="serve the protecting proxy in front of an MCP server")
    p.add_argument("--config", type=Path, required=True, help="proxy TOML (see docs)")
    up = p.add_mutually_exclusive_group(required=True)
    up.add_argument("--upstream-url", help="upstream Streamable HTTP endpoint")
    up.add_argument("--upstream-stdio", help="command that starts the upstream on stdio")
    p.add_argument("--upstream-mode", default="legacy", help="MCP connect mode upstream")
    p.add_argument("--timeout", type=float, default=30.0, help="seconds per upstream request")
    p.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    p.add_argument("--port", type=int, default=8100)
    for command in (c, ini, p):
        command.add_argument(
            "--header",
            action="append",
            default=[],
            metavar="NAME=VARIABLE",
            help="send this HTTP header; its value is read from the environment variable",
        )
        command.add_argument(
            "--pass-env",
            action="append",
            default=[],
            metavar="VARIABLE",
            help="give this environment variable to the server that is started (stdio)",
        )
    for name, text in (
        ("pending", "list calls that wait for approval or for a release"),
        ("approve", "approve an irreversible operation"),
        ("release", "resolve a held (unknown) operation after checking"),
    ):
        o = sub.add_parser(name, help=text)
        o.add_argument("--config", type=Path, required=True)
        if name != "pending":
            o.add_argument(
                "key",
                help="the key that the refusal or `pending` shows, or its first 12 characters",
            )
        if name == "approve":
            o.add_argument("--by", required=True, help="who approves (recorded)")
        if name == "release":
            o.add_argument("--verified", required=True, choices=["not-executed", "completed"])
            o.add_argument("--response", help="for completed: the result to replay, as JSON")
            o.add_argument("--by", help="who checked (recorded)")
    h = sub.add_parser("overhead", help="latency through the proxy against a direct call")
    h.add_argument("--calls", type=int, default=300)
    h.add_argument("--warmup", type=int, default=20)
    h.add_argument("--date", help="date for the report (default: today)")
    h.add_argument("--out", type=Path, help="write the Markdown report here")
    h.add_argument("--json", type=Path, help="write the raw statistics here")
    lib = sub.add_parser("libraries", help="protection libraries on the five hard cases")
    lib.add_argument(
        "--adapter",
        action="append",
        required=True,
        help="reference, reference+<bug>, or path/to/adapter.py (repeatable)",
    )
    lib.add_argument("--out", type=Path, help="merge the rows into this JSON file")
    lib.add_argument("--doc", type=Path, help="with --out: render the Markdown report here")
    s = sub.add_parser("sim", help="simulate the reference protocol over many seeds")
    s.add_argument("--seeds", type=int, default=200, help="seeds per service mode")
    s.add_argument("--start", type=int, default=0, help="block number: seeds start at start*seeds")
    s.add_argument("--out", type=Path, help="write failing seeds here as JSON")
    args = parser.parse_args(argv)
    if args.command in NEEDS_CHECKOUT:
        from oncecall.resources import CheckoutNeeded, require_checkout

        try:
            require_checkout(args.command)
        except CheckoutNeeded as exc:
            print(exc)
            return 2
    if args.command == "demo":
        from oncecall import demo

        text, held = demo.run()
        print(text)
        return 0 if held else 1
    if args.command == "sim":
        return run_sim(args)
    if args.command == "libraries":
        return run_libraries(args)
    if args.command == "overhead":
        return run_overhead(args)
    if args.command == "proxy":
        return run_proxy(args)
    if args.command in ("pending", "approve", "release"):
        return run_operator(args)
    if args.command == "ops":
        return run_ops(args)
    if args.command == "site-data":
        return run_site_data(args)
    if args.command == "dataset":
        return run_dataset(args)
    if args.command == "rephrase":
        return run_rephrase(args)
    if args.command == "bench":
        return run_bench(args)
    if args.command == "frameworks":
        return run_frameworks(args)
    if args.command == "audit":
        return run_audit(args)
    if args.command == "check":
        return run_check(args)
    if args.command == "init":
        return run_init(args)
    if args.command == "reproduce":
        from oncecall import reproduce

        if args.list or not args.target:
            print(reproduce.listing())
            return 0 if args.list else 2
        text, code = reproduce.run(args.target, args.timeout)
        print(text)
        return code
    if args.command == "world":
        return serve_world(args)
    if args.command == "matrix":
        print("Runs with a repeated side effect (simulated payments service)")
        print(matrix(args.seeds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
