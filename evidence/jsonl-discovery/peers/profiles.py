"""One query per command. Every projection reads the original regular file."""
SAME = ("rjaq","jq","jaq","gojq","qj","sjq","zq")
FILES = ("small","discarded","nested","selected")
STDIN = {"sq","dasel","ndjson-map","jsonfilter"}
SEED = 711
PATH = "{file}"

def profiles():
    p=PATH
    polars=('import sys; sys.path.insert(0,sys.argv[1]); import polars as pl; '
            'pl.scan_ndjson(sys.argv[2],credential_provider=None).select("n")'
            '.collect(engine="streaming").write_csv(sys.stdout,include_header=False,quote_style="non_numeric")')
    args={
        **{n:["-c",".n",p] for n in SAME},
        "qq":["-i","jsonl","-c",".[] | .n",p],
        "tq":["-i","jsonl","-c",".n",p],
        "fq":["-c","-d","jsonl",".[] | .n",p],
        "yq":["-p=json","-o=json","-I=0",".n",p],
        "fx":["--strict",p,"x => JSON.stringify(x.n)"],
        "jello":["-Scl","(x.n for x in _)", "-f",p],
        "mlr":["--ijsonl","put","-q","print json_stringify($n)",p],
        "polars":["-c",polars,"{polars_root}",p],
        "duckdb":["-batch","-noheader","-list",":memory:","-c",
                  f"SET threads=1; SELECT to_json(n) FROM read_ndjson('{p}')"],
        "qsv":["sqlp","SKIP_INPUT",f"SELECT n FROM read_ndjson('{p}')","--format","csv","--streaming","--quiet"],
        "dsq":[p,"SELECT n FROM {}"],
        "sq":["sql","--text","--no-header","SELECT json_quote(n) FROM data"],
        "trdsql":["-ijson","-oraw","SELECT n FROM "+chr(96)+p+chr(96)],
        "logq":["query","SELECT n FROM it","--table","it:jsonl="+p,"--output","csv","--threads","1"],
        "jsift":["--file",p,"--format","tsv","SELECT","n"],
        "super":["-i","json","-j","-c","values n",p],
        "jg":["--porcelain","-f","jsonl","[*].n",p],
        "jdx":["--non-interactive","-i","ndjson","-o","ndjson","-Q",".[*].n",p],
        "jql":["-s","-i",'"n"',p],
        "jp":["-c","-f",p,"[].n"],
        "jj":["-n","-i",p,"..#.n"],
        "dasel":["-i","json","-o","json","--compact","n"],
        "nu":["--no-config-file","--commands",f'open --raw {p} | from json --objects --strict | each {{|r| $r.n | to json --raw | print }} | ignore'],
        "jonq":[p,"select n","--ndjson","-r"],
        "flatjsonl":["-input",p,"-raw","/dev/stdout","-get-key",".n","-verbosity","0"],
        "ndjson-map":["d.n"],
        "jsonfilter":["n"],
    }
    return {name:dict(args=argv, group="identical" if name in SAME else "native-stdin" if name in STDIN else "native-file") for name,argv in args.items()}
