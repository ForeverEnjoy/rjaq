"""Apply one isolated probe to a disposable copy of src/. Never used for timing."""
import argparse
from pathlib import Path


def patch(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError((path, old))
    path.write_text(text.replace(old, new))


def stale(root):
    # Let an earlier match survive when a later ancestor projects to {}.
    # Limit the mutation to a fixed slice so buffered serial input remains an oracle.
    patch(root / "json.rt", """                } else if let Value::Str(key) = key {
                    fields.insert(key, value);
                }""", """                } else if let Value::Str(key) = key {
                    if !(S::FIXED && matches!(keep, Keep::Path(_, _, _))
                        && fields.field(&key).is_some()
                        && matches!(&value, Value::Object(o) if o.is_empty()))
                    {
                        fields.insert(key, value);
                    }
                }""")


def count(root):
    path = root / "json.rt"
    patch(path, "use std::cmp::Ordering;", """use std::cmp::Ordering;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

pub(crate) static COPIED: AtomicUsize = AtomicUsize::new(0);
pub(crate) static LARGE: AtomicUsize = AtomicUsize::new(0);
pub(crate) static MEMBERS: AtomicUsize = AtomicUsize::new(0);
""")
    patch(path, "                    result.extend_from_bytes(plain);", """                    result.extend_from_bytes(plain);
                    if S::FIXED && matches!(self.syntax, Syntax::Input) {
                        COPIED.fetch_add(plain.len(), Relaxed);
                        if plain.len() >= 65536 { LARGE.fetch_add(plain.len(), Relaxed); }
                    }""")
    patch(path, "            if retain || keys_only {", """            if retain || keys_only {
                if S::FIXED && matches!(self.syntax, Syntax::Input) {
                    MEMBERS.fetch_add(1, Relaxed);
                }""")
    patch(root / "parallel.rt", """    if mode == "probe" {
        let s = &request.stats;""", """    if mode == "probe" || mode == "late" {
        use std::sync::atomic::Ordering::Relaxed;
        use crate::json::{COPIED, LARGE, MEMBERS};
        let s = &request.stats;
        let reason = match s.resume {
            None => "none",
            Some(Resume::Launch) => "launch",
            Some(Resume::Window) => "window",
            Some(Resume::Budget) => "budget",
            Some(Resume::Evaluation) => "evaluation",
        };
        eprintln!("{} {} {} {} {}", reason, s.late, COPIED.load(Relaxed), LARGE.load(Relaxed), MEMBERS.load(Relaxed));""")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["count", "stale"])
    parser.add_argument("src", type=Path)
    args = parser.parse_args()
    (count if args.mode == "count" else stale)(args.src)
