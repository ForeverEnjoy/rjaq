from pathlib import Path
import json,statistics,collections
import paired as p
f=Path("interrupted/ab1.jsonl")
p.require(p.sha(f)=="1eeb13888030154956d32d55ff3b14b4eab8360a167a2d96c1e07e1c1c19810e","original prefix")
meta,*body=f.read_bytes().splitlines()
hdr=json.loads(meta)
p.require(hdr["noise"]==p.sha(Path("trials/noise.json")),"calibration")
p.require(len(body)==2797,"prefix length")
trials=collections.defaultdict(list)
for raw,expected in zip(body,p.schedule("ab1")):
    *key,row=json.loads(raw)
    p.require(tuple(key)==expected,key)
    p.validate(row,key[0],p.expected(key[2],hdr["files"]))
    if key[1]:trials[f"{key[2]}.{key[3]}"].append([*key,row])
p.require(key==["time",46,"events",1,0,"a"],key)
out={"sha256":p.sha(f),"exit_status":143,"measurements":len(body)-60,"warmups":60,"completed_pairs":(len(body)-60)//2,"unpaired_side":key,"cells":{}}
out["unpaired_record"]=trials["events.1"].pop()
p.require(out["unpaired_record"][:-1]==key,key)
p.require(sum(map(len,trials.values()))==2*out["completed_pairs"],"only complete pairs")
for k,samples in trials.items():
    for i in range(0,len(samples),2):
        left,right=samples[i:i+2]
        p.require(left[:4]==right[:4] and {left[5],right[5]}=={"a","b"} and [left[4],right[4]]==[0,1],"pair order")
    stats={}
    for side in "ab":
        rows=[row[-1] for row in samples if row[5]==side]
        first=[x["first_record_ns"]/1e6 for x in rows]
        stats[side]=dict(n=len(rows),wall_ms=statistics.median(x["wall_ns"]/1e6 for x in rows),
                         first_ms=statistics.median(first),
                         first_p95_ms=sorted(first)[(len(rows)*95-1)//100],
                         cpu_ms=statistics.median((x["user_us"]+x["system_us"])/1e3 for x in rows))
    out["cells"][k]=stats
print(p.dump(out))
