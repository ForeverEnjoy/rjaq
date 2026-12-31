"""Each argument vector is supplied directly, with no shell or output adaptation."""
IDENTICAL = ("rjaq", "jq", "jaq", "gojq", "qj", "sjq", "zq")
NATIVE = (
    "qq", "tq", "fq", "yq", "fx", "jello", "mlr", "polars", "duckdb", "qsv", "dsq",
    "sq", "trdsql", "logq", "jsift", "super", "jg", "jdx", "jql", "jp", "jj", "dasel",
    "nu", "jonq", "flatjsonl", "ndjson-cli", "jsonfilter", "jora",
)
TOOLS = IDENTICAL + NATIVE
EXPLICIT = {"qj-4": ("qj", ["--threads", "4"]), "sjq-4": ("sjq", ["--threads", "4"]),
            "sjq-check": ("sjq", ["--no-od"])}
REDIRECT = {"sq", "dasel", "ndjson-cli", "jsonfilter"}


def command(name, mode, query, filename):
    pipe = mode == "pipe"
    tail = [] if pipe else [filename]
    source = "/dev/stdin" if pipe else filename
    whole = query == "."
    key = query[1:]
    path = [] if whole else key.split(".")
    if name in IDENTICAL:
        return ["-c", query, *tail]
    if name in ("qq", "tq", "fq"):
        parse = ["-d", "jsonl"] if name == "fq" else ["-i", "jsonl"]
        return [*parse, "-c", query if name == "tq" else ".[] | (" + query + ")", *tail]
    if name == "yq":
        return ["-p=json", "-o=json", "-I=0", query, *tail]
    if name == "fx":
        value = "x" + "".join("?." + part for part in path)
        return ["--strict", *tail, f"x => JSON.stringify({value} ?? null)"]
    if name == "jello":
        value = "x" if whole else "x" + query
        return ["-Scl", f"({value} for x in _)", *([] if pipe else ["-f", filename])]
    if name == "mlr":
        value = "$*" if whole else "$" + path[0] + "".join(f'["{k}"]' for k in path[1:])
        return ["--ijsonl", "put", "-q", "print json_stringify(" + value + ")", *tail]
    if name == "polars":
        src = "sys.stdin.buffer" if pipe else "sys.argv[2]"
        if whole:
            expr = '.collect(engine="streaming").write_ndjson(sys.stdout.buffer)'
        else:
            col = f'pl.col("{path[0]}")' + "".join(f'.struct.field("{k}")' for k in path[1:])
            expr = (f'.select({col}).collect(engine="streaming")'
                    '.write_csv(sys.stdout,include_header=False,quote_style="non_numeric",null_value="null")')
        script = ("import sys; sys.path.insert(0,sys.argv[1]); import polars as pl; "
                  f"pl.scan_ndjson({src},credential_provider=None){expr}")
        return ["-c", script, "{polars_root}", *tail]
    if name == "duckdb":
        value = "r" if whole else "r" + query
        sql = f"SET threads=4; SELECT to_json({value}) FROM read_ndjson('{source}') AS r"
        return ["-batch", "-noheader", "-list", ":memory:", "-c", sql]
    if name == "qsv":
        sql = f"SELECT {'*' if whole else key} FROM read_ndjson('{source}')"
        return ["sqlp", "SKIP_INPUT", sql, "--format", "jsonl" if whole else "csv", "--streaming", "--quiet"]
    if name == "logq":
        return ["query", "SELECT " + ("*" if whole else key + " AS n") + " FROM it",
                "--table", "it:jsonl=" + ("stdin" if pipe else filename),
                "--output", "ndjson" if whole else "csv", "--threads", "4"]
    if name in ("dsq", "sq", "trdsql"):
        value = "*" if whole else path[0] if len(path) == 1 else f"json_extract({path[0]},'$.{path[1]}')"
        if name == "sq":
            if whole:
                return ["sql", "--jsonl", "SELECT * FROM data"]
            return ["sql", "--text", "--no-header", f"SELECT json_quote({key.replace('.', '_')}) FROM data"]
        if name == "dsq":
            column = "*" if whole else f'"{key}" AS n'
            return [*(["-s", "jsonl"] if pipe else tail), f"SELECT {column} FROM {{}}"]
        operand = "stdin" if pipe else chr(96) + filename + chr(96)
        return ["-ijson", "-ojsonl" if whole else "-oraw", f"SELECT {value} FROM {operand}"]
    if name == "super":
        return ["-i", "json", "-j", "-c", "values " + ("this" if whole else key),
                *(["-"] if pipe else tail)]
    if name == "nu":
        read = "$in" if pipe else "open --raw " + filename
        value = "$r" if whole else "$r" + query
        expr = f"{read} | from json --objects --strict | each {{|r| {value} | to json --raw | print }} | ignore"
        return ["--no-config-file", *(["--stdin"] if pipe else []), "--commands", expr]
    if name == "ndjson-cli":
        return ["d" if whole else f"d{query} === undefined ? null : d{query}"]
    if name == "jsift":
        head = [] if pipe else ["--file", filename]
        if whole:
            return [*head, "n" if filename == "short.jsonl" else "id", "exists"]
        return [*head, "--format", "tsv", "SELECT", key]
    if name == "jg":
        return ["--porcelain", "-f", "jsonl", "[*]" + ("" if whole else query), *tail]
    if name == "jdx":
        expr = ".[*]" + ("" if whole else query)
        return ["--non-interactive", "-i", "ndjson", "-o", "ndjson", "-Q", expr, *tail]
    if name == "jql":
        return ["-s", "-i", "".join(f'"{k}"' for k in path), *tail]
    if name == "jp":
        return ["-c", *([] if pipe else ["-f", filename]), "[]" + ("" if whole else query)]
    if name == "jj":
        return ["-n", *([] if pipe else ["-i", filename]), "..#.@this" if whole else "..#" + query]
    if name == "dasel":
        return ["-i", "json", "-o", "json", "--compact", *([] if whole else [key])]
    if name == "jonq":
        return ["-" if pipe else filename, "select " + ("*" if whole else key), "--ndjson",
                *(["-f", "jsonl"] if whole else ["-r"])]
    if name == "flatjsonl":
        return ["-input", source, "-raw", "/dev/stdout", *([] if whole else ["-get-key", query]), "-verbosity", "0"]
    if name == "jsonfilter":
        return [] if whole else [key]
    if name == "jora":
        return [*([] if pipe else ["-i", filename]), "-e", "jsonl", "-q", "$" if whole else f"map(=>{key})"]
    raise ValueError(name)


def jobs(cases):
    for profile in (*IDENTICAL, *EXPLICIT, *NATIVE):
        name, options = EXPLICIT.get(profile, (profile, []))
        for mode in ("file", "pipe"):
            for case, spec in cases.items():
                group = ("explicit" if profile in EXPLICIT else "identical" if profile in IDENTICAL else
                         "redirect" if mode == "file" and name in REDIRECT else "native")
                args = command(name, mode, spec["filter"], spec["input"]["path"])
                yield dict(profile=profile, program=name, mode=mode, case=case, group=group, args=options + args)
