"""Linux byte and flow checks on two verified CLIs. No latency measurement."""
import argparse
from array import array
import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess as sp
import tempfile
import termios
import time

FILE = "events.jsonl"
PATH = ".usage.total_tokens"
WAIT = 15
REQUESTS = (0, 1, 2, 4, 8)


def check(condition, context):
    if not condition:
        raise ValueError(context)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def report(**data):
    print(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")), flush=True)


def identify(exe, adapter):
    cli = exe.read_bytes()
    check(cli == Path(str(exe) + ".verdict").read_bytes(), exe)
    return dict(cli=sha(cli), replay=sha(adapter.read_bytes()))


def diagnostic(structured, file, category, line=0, byte=0):
    if not category:
        return b""
    status = 2 if category == "io" else 5
    message = {"input": f"input starting at line {line}: expected JSON value at byte {byte}",
               "evaluation": 'cannot index [1,2] with "n"',
               "io": "No space left on device (os error 28)"}[category]
    if not structured:
        return ("Error: " + (file + ": " if file else "") + message + "\n").encode()
    data = dict(kind="diagnostic")
    if category == "input":
        data.update(line=line, byte=byte)
    data.update(file=file or "<stdin>", category=category, message=message, status=status)
    if category == "input":
        data.update(code="invalid_input")
    return (json.dumps(data, separators=(",", ":")) + "\n").encode()


def checked(status, out, err, want, context):
    check((status, out, err) == want, (context, status, out[:32], err[:240]))
    return dict(status=status, stdout_bytes=len(out), stdout_sha256=sha(out),
                prefix=out[:32].decode(), stderr=err.decode())


def queued(fd):
    count = array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, count, True)
    return count[0]


def await_depth(proc, fd, target):
    # A progress watchdog, with no bound on performance beyond detecting a hang.
    deadline = time.monotonic() + WAIT
    while queued(fd) != target:
        check(proc.poll() is None and time.monotonic() < deadline, ("depth", target, proc.args))
        time.sleep(0.001)


def tasks(proc):
    return len(os.listdir(f"/proc/{proc.pid}/task"))


def interactive(root, cmd, parts, want):
    # Keep the write end outside communicate() so we can observe failure before EOF.
    reader, writer = os.pipe()
    seen = bytearray()
    observations = []
    with os.fdopen(reader, "rb") as src, os.fdopen(writer, "wb", buffering=0) as send, \
            sp.Popen(cmd, cwd=root, stdin=src, stdout=sp.PIPE, stderr=sp.PIPE) as p:
        try:
            for data, line in parts:
                check(send.write(data) == len(data), cmd)
                if line is None:
                    break  # The last chunk contains the first error and a subsequent good row.
                await_depth(p, writer, 0)
                for char in line:
                    check(select.select([p.stdout], [], [], WAIT)[0], ("stalled", cmd))
                    piece = os.read(p.stdout.fileno(), 1)
                    check(piece == bytes([char]), ("byte", cmd, piece, char))
                    seen.extend(piece)
                check(not send.closed and p.poll() is None and tasks(p) == 1, cmd)
                check(queued(p.stdout) == queued(p.stderr) == 0, ("early output", cmd))
                observations.append([len(data), len(seen)])
            if not want[0]:
                send.close()
            out, err = p.communicate(timeout=WAIT)
            check(send.closed == (want[0] == 0), cmd)
            result = checked(p.returncode, bytes(seen) + out, err, want, cmd)
            return dict(**result, open_writer=observations, failed_before_eof=not send.closed)
        finally:
            if p.poll() is None:
                p.kill()


def blocked(root, cmd, workers, broken, want):
    with sp.Popen(cmd, cwd=root, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE, pipesize=4096) as p:
        try:
            size = fcntl.fcntl(p.stdout, fcntl.F_GETPIPE_SZ)
            check(size == 4096, size)
            await_depth(p, p.stdout, size)
            live = tasks(p)
            check(p.poll() is None and live == 1 + workers and queued(p.stderr) == 0, (cmd, live))
            first = os.read(p.stdout.fileno(), 3) + os.read(p.stdout.fileno(), 5)
            check(first == b'"00000"\n', first)
            if broken:
                p.stdout.close()
                status = p.wait(timeout=WAIT)
                result = checked(status, first, p.stderr.read(), (141, first, b""), cmd)
            else:
                out, err = p.communicate(timeout=WAIT)
                result = checked(p.returncode, first + out, err, want, cmd)
            return dict(**result, depth=size, live_tasks=live, prefix_only=broken)
        finally:
            if p.poll() is None:
                p.kill()


def replay(root, adapter, rows, want, oversize):
    cmd = [adapter, "probe", "4", "-c", PATH, FILE]
    p = sp.run(cmd, cwd=root, capture_output=True, timeout=WAIT)
    counters, raw, err = p.stderr.split(b"\n", 2)
    result = checked(p.returncode, p.stdout, err, want, cmd)
    reason = counters.split()[0].decode()
    stats = raw.split()
    committed = 4096 if oversize else len(rows)
    offset = sum(map(len, rows[:committed])) - 1
    check((reason, int(stats[5]), int(stats[6])) == ("window" if oversize else "none", committed, offset), raw)
    check(stats[:3] == [b"4"] * 3 and int(stats[8]) * 4 <= 524288, raw)
    return dict(**result, counters=counters.decode(), stats=raw.decode(), reason=reason, committed=committed,
                offset=offset)


def pipes(root, cli, flags, structured):
    first = b'{"a":{"n":3}}\n'
    later = b'{"a":{"n":17}}\n'
    for name, query, parts, out, category, byte in [
        ("split", ".a.n", [(b'{"a":{"n":"\xe9', b""), (b'\x9b\xaa"},"tail":[0', b""),
                           (b']}\n', '"雪"\n'.encode()), (b'{"a":{"n":1},"\\u00', b""),
                           (b'61":{"k":2}}\n', b"null\n"), (later, b"17\n")],
         '"雪"\nnull\n17\n'.encode(), "", 0),
        ("duplicate", ".n", [(b'{"n":1,"\\u00', b""), (b'6e":3}\n', b"3\n")], b"3\n", "", 0),
        ("bad", ".n", [(b'{"n":3}\n', b"3\n"), (b'{"n":2,"ok":true,"tail":[1', b""),
                        (b',]}\n{"n":17}\n', None)], b"3\n", "input", 27),
        ("nested", ".a.n", [(first, b"3\n"), (b'{"a":{"n":1},"x":[1', b""),
                             (b',]}\n' + later, None)], b"3\n", "input", 20),
        ("wrong", ".a.n", [(first, b"3\n"), (b'{"a":{"n":1},"\\u0061":[1,2]}\n' + later, None)],
         b"3\n", "evaluation", 0),
    ]:
        data = b"".join(p[0] for p in parts)
        want = (5 if category else 0, out, diagnostic(structured, "", category, 2, byte))
        for flush in ([], ["--unbuffered"]):
            cmd = [cli, *flags, *flush, query]
            yield dict(case=name, mode="stdin", args=cmd[1:], input_sha256=sha(data),
                       **interactive(root, cmd, parts, want))


def controls(root, cli, flags, structured):
    # Repeat the short examples verbatim, then add trailing whitespace outside
    # all records so a regular file reaches the public 64 KiB dispatch size.
    first = b'{"a":{"n":3}}\n'
    later = b'{"a":{"n":17}}\n'
    for name, query, src, out, category, byte in [
        ("duplicate", ".n", b'{"n":1,"\\u006e":3}\n', b"3\n", "", 0),
        ("ancestor", ".a.n", b'{"a":{"n":1},"\\u0061":{"k":2}}\n', b"null\n", "", 0),
        ("bad", ".n", b'{"n":3}\n{"n":2,"ok":true,"tail":[1,]}\n{"n":17}\n', b"3\n", "input", 27),
        ("nested", ".a.n", first + b'{"a":{"n":1},"x":[1,]}\n' + later, b"3\n", "input", 20),
        ("wrong", ".a.n", first + b'{"a":{"n":1},"\\u0061":[1,2]}\n' + later, b"3\n", "evaluation", 0),
    ]:
        expected = (5 if category else 0, out, diagnostic(structured, FILE, category, 2, byte))
        cmd = [cli, *flags, query, FILE]
        for mode, data in (("tiny", src), ("threshold", src.ljust(65536, b" "))):
            (root / FILE).write_bytes(data)
            p = sp.run(cmd, cwd=root, stdin=sp.DEVNULL, capture_output=True, timeout=WAIT)
            yield dict(case=name, mode=mode, args=cmd[1:], input_sha256=sha(data),
                       **checked(p.returncode, p.stdout, p.stderr, expected, cmd))


def files(root, cli, adapter, flags, structured, request, workers):
    rows = [b'{"usage":{"total_tokens":"%05d"},"message":""}\n' % i for i in range(8192)]
    expected = b"".join(b'"%05d"\n' % i for i in range(len(rows)))
    for name in ("regular", "oversize", "bad_suffix"):
        if name == "oversize":
            data = rows.copy()
            data[4096] = data[4096][:-3] + b"x" * 524288 + b'"}\n'
        elif name == "bad_suffix":
            data = rows + [b'{"usage":{"total_tokens":0},"x":[1,]}\n', rows[0]]
        else:
            data = rows
        src = b"".join(data)
        (root / FILE).write_bytes(src)
        category = "input" if name == "bad_suffix" else ""
        byte = data[-2].find(b"]") if category else 0
        want = (5 if category else 0, expected, diagnostic(structured, FILE, category, len(rows) + 1, byte))
        cmd = [cli, *flags, PATH, FILE]
        spec = dict(case=name, args=cmd[1:], input_sha256=sha(src))
        for broken in (False, True):
            yield dict(**spec, mode="close" if broken else "drain", **blocked(root, cmd, workers, broken, want))
        if request == 4 and not structured and not category:
            yield dict(case=name, mode="probe", args=["probe", "4", "-c", PATH, FILE], input_sha256=sha(src),
                       **replay(root, adapter, data, want, name == "oversize"))
        if name == "bad_suffix":
            reader, writer = os.pipe()
            os.close(reader)
            with os.fdopen(writer, "wb") as sink:
                p = sp.run(cmd, cwd=root, stdin=sp.DEVNULL, stdout=sink, stderr=sp.PIPE, timeout=WAIT)
            yield dict(**spec, mode="preclosed", **checked(p.returncode, b"", p.stderr, (141, b"", b""), cmd))
            with open("/dev/full", "wb") as full:
                p = sp.run(cmd, cwd=root, stdin=sp.DEVNULL, stdout=full, stderr=sp.PIPE, timeout=WAIT)
            error = diagnostic(structured, FILE, "io")
            yield dict(**spec, mode="full", **checked(p.returncode, b"", p.stderr, (2, b"", error), cmd))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "base_counter", "new_counter"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    pairs = {"before": (args.before.resolve(), args.base_counter.resolve()),
             "after": (args.after.resolve(), args.new_counter.resolve())}
    identities = {key: identify(*v) for key, v in pairs.items()}
    cpus = sorted(os.sched_getaffinity(0))
    check(len(cpus) >= 8, cpus)
    check(identities["before"]["cli"] != identities["after"]["cli"], "Use two different CLIs")
    report(cpus=cpus, executables=identities, script_sha256=sha(Path(__file__).read_bytes()))
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as wd:
        root = Path(wd)
        for n in REQUESTS:
            available = min(n, len(cpus)) if n > 1 else 0
            for structured in (False, True):
                flags = ["-c", *(["--threads", str(n)] if n else []), *(["--json-errors"] if structured else [])]
                reference = None
                for label, (cli, adapter) in pairs.items():
                    results = [*pipes(root, cli, flags, structured), *controls(root, cli, flags, structured),
                               *files(root, cli, adapter, flags, structured, n, available)]
                    for result in results:
                        report(build=label, **result)
                    comparable = [{k: v for k, v in r.items() if k not in ("counters", "stats")} for r in results]
                    if reference is None:
                        reference = comparable
                    check(reference == comparable, (n, structured, label))
    check({key: identify(*v) for key, v in pairs.items()} == identities, "artifact changed")


if __name__ == "__main__":
    main()
