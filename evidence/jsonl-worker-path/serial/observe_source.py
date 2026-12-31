"""Instrument a disposable copy of the real CLI. Do not alter dispatch or force workers."""
import argparse
from pathlib import Path

KEYS = ("calls", "reads", "visits", "completed", "eof", "read_error", "visit_error",
        "direct_rows", "stops")


def replace(path, old, new):
    data = path.read_text()
    if data.count(old) != 1:
        raise ValueError((path, old))
    path.write_text(data.replace(old, new))


def add(key):
    return f"OBS_{key.upper()}.fetch_add(1, ObsRelaxed);"


def patch(root):
    main = root / "main.rt"
    declarations = "\n".join(f"static OBS_{key.upper()}: ObsCount = ObsCount::new(0);" for key in KEYS)
    counters = ", ".join(f"OBS_{key.upper()}.load(ObsRelaxed)" for key in KEYS)
    report = 'eprintln!("@loop counts ' + " ".join(["{}"] * len(KEYS)) + '", ' + counters + ');'
    replace(main, "mod aggregate;", """use std::sync::atomic::{AtomicUsize as ObsCount, Ordering::Relaxed as ObsRelaxed};
""" + declarations + """
mod aggregate;""")
    # Keep the same loop, read, borrowed argument, and each of the four terminal/continue branches.
    replace(main, """    'records: loop {
        match read(()) {
            Ok(Some(value)) => match apply(&value) {
                Ok(()) => {}
                Err(error) => break Err(error),
            },
            Ok(None) => break Ok(()),
            Err(error) => break Err(error),
        }
    }""", f"""    {add("calls")}
    'records: loop {{
        {add("reads")}
        match read(()) {{
            Ok(Some(value)) => {{
                {add("visits")}
                match apply(&value) {{
                    Ok(()) => {{ {add("completed")} }}
                    Err(error) => {{ {add("visit_error")} break Err(error) }}
                }}
            }},
            Ok(None) => {{ {add("eof")} break Ok(()) }},
            Err(error) => {{ {add("read_error")} break Err(error) }},
        }}
    }}""")
    label = "        let strategy = plan.strategy();"
    replace(main, label, label + '\n        eprintln!("@loop execute {}", strategy);')
    direct = "                while let Some(row) = json.read_projected(&fields)? {"
    replace(main, direct, direct + "\n                    " + add("direct_rows"))
    finish = "    finish(&opts, &report, result);"
    replace(main, finish, "    " + report + "\n" + finish)

    # These messages occur only after the real joins and on actual stream conversion.
    parallel = root / "parallel.rt"
    done = "            self.stats.joined = self.stats.joined.saturating_add(1);\n        }"
    replace(parallel, done, done + """
        let s = &self.stats;
        let reason = match s.resume {
            None => "none",
            Some(Resume::Launch) => "launch",
            Some(Resume::Window) => "window",
            Some(Resume::Budget) => "budget",
            Some(Resume::Evaluation) => "evaluation",
        };
        eprintln!("@loop pool {} {} {} {} {} {} {} {} {} {}",
            self.workers, s.started, s.joined, s.active, s.scheduled, s.evaluated, s.committed,
            s.offset, reason, result.is_err());""")
    stop = "    pub(super) fn stop(&self) {"
    replace(root / "parallel/worker.rt", stop, stop + """
        crate::OBS_STOPS.fetch_add(1, Ordering::Relaxed);""")
    handoff = "    pub(crate) fn into_serial(self) -> Stream<Window<R>> {"
    replace(root / "json/ranges.rt", handoff, handoff + """
        eprintln!("@loop resume {} {} {} {}", self.committed.number, self.committed.end,
            self.committed.line, self.pending.len());""")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    original = parser.parse_args().directory.resolve()
    if original.name != "src" or not (original.parent / "observer-build").is_file():
        raise ValueError("Use the build_observer.sh scratch directory")
    patch(original)
