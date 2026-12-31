"""Linux one-core timing shared by the discovery controls and the public CLI survey."""
from contextlib import suppress
from pathlib import Path
import os, select, signal, subprocess, time

TIME_SHA256 = "8f691f006f1e922e59889531a641409df3652f95095bf492191dfac1c61c57ab"
MAX_NS, MAX_KIB = 120_000_000_000, 4 << 20
ENV = dict(PATH="/usr/bin:/bin", USER="bench", LC_ALL="C.UTF-8", TZ="UTC", NO_COLOR="1",
           QSV_NO_UPDATE="1", QSV_NO_NEWS="1", POLARS_MAX_THREADS="1", OMP_NUM_THREADS="1",
           GOMAXPROCS="1", RAYON_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")

def environment(work):
    name = str(Path(work).resolve())
    return dict(ENV, HOME=name, TMPDIR=name, XDG_CACHE_HOME=name)

def tool_pid(wrapper):
    # Some kernels omit the optional task/children interface. The wrapper
    # starts a fresh session. GNU time has exactly one direct child here.
    try:
        return int(Path(f"/proc/{wrapper}/task/{wrapper}/children").read_text().split()[0])
    except FileNotFoundError:
        pass
    with os.scandir("/proc") as processes:
        for entry in processes:
            if not entry.name.isdecimal():
                continue
            pid = int(entry.name)
            try:
                if pid != wrapper and os.getpgid(pid) == wrapper:
                    stat = Path(entry.path, "stat").read_bytes().rsplit(b") ", 1)[-1].split()
                    if int(stat[1]) == wrapper:
                        return pid
            except (ProcessLookupError, FileNotFoundError):
                continue
    return None

def trial(cmd, source, work, timer, stdin=False):
    """Run one direct argument vector, with output files in a fresh work directory."""
    work = Path(work).resolve()
    cost = work / "cost"
    cost.unlink(missing_ok=True)
    argv = ["/usr/bin/prlimit", "--core=0", "--fsize=1073741824", "--",
            str(Path(timer).resolve()), "-q", "-o", "cost", "-f", "%M %I %O", "--", *cmd]
    env = environment(work)
    timeout = memory_limit = False
    pagesize = os.sysconf("SC_PAGE_SIZE")
    with (Path(source) if stdin else Path(os.devnull)).open("rb") as inp, \
            (work / "stdout").open("wb") as out, (work / "stderr").open("wb") as err:
        start = time.monotonic_ns()
        with subprocess.Popen(argv, cwd=work, env=env, stdin=inp, stdout=out, stderr=err,
                              start_new_session=True) as child:
            fd = os.pidfd_open(child.pid)
            pid = None
            try:
                while not select.select([fd], [], [], 0.05)[0]:
                    timeout = time.monotonic_ns() - start >= MAX_NS
                    try:
                        pid = pid or tool_pid(child.pid)
                        if pid is None:
                            raise ProcessLookupError
                        pages = int(Path(f"/proc/{pid}/statm").read_text().split()[1])
                        memory_limit = pages * pagesize > MAX_KIB * 1024
                    except (FileNotFoundError, ProcessLookupError, IndexError):
                        pass
                    if timeout or memory_limit:
                        with suppress(ProcessLookupError):
                            os.killpg(child.pid, signal.SIGKILL)
                        break
                status = child.wait()
                wall_ns = time.monotonic_ns() - start
            except BaseException:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                raise
            finally:
                os.close(fd)
    peak = reads = writes = None
    if not (timeout or memory_limit):
        peak, reads, writes = map(int, cost.read_text().split())
        memory_limit = peak > MAX_KIB
    return dict(exit=status, wall_ns=wall_ns, peak_kib=peak, block_in=reads, block_out=writes,
                timeout=timeout or wall_ns > MAX_NS, memory_limit=memory_limit)
