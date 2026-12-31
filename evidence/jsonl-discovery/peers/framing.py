"""Recreate even the rejected output streams from the generated inputs."""
from pathlib import Path
import argparse, hashlib, json

ROOT=Path(__file__).resolve().parent

def digest(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())

def observations(data):
    cases={}
    for name in ('small','discarded','nested','selected'):
        out=(data/(name+'.out')).read_bytes()
        source=(data/(name+'.jsonl')).read_bytes()
        rows=out.splitlines()
        plain=out.replace(b'"',b'') if name=='selected' else out
        objects=[b'{"n":'+r+b'}' for r in rows]
        cases[name]=dict(out=out,source=source,plain=plain,rows=len(rows),array=b'['+b','.join(rows)+b']\n',
                         blank=b'\n\n'.join(rows)+b'\n',objects=b'\n'.join(objects)+b'\n',
                         wrapped=b'['+b',\n'.join(objects)+b']\n')
    return cases

def streams(row,c):
    n=row['tool']
    out=c['out']
    err=b''
    if row['match']:
        return out,err,'exact'
    if row['timeout']:
        return out[:row['stdout']['bytes']],err,'prefix before timeout'
    if n=='qq':
        text=row['case']+'.jsonl: error parsing input: error reading JSONL: bufio.Scanner: token too long\n'
        return text.encode(),err,'line too long'
    if n=='qsv':return b'n\n'+c['plain'],err,'CSV with header'
    if n=='dsq':return c['wrapped'],err,'array of objects'
    if n in ('sq','trdsql','logq','jsift'):return c['plain'],err,'unquoted string'
    if n=='jdx':return c['source'][:-1],err,'input objects without last LF'
    if n=='jp':return b'null\n',err,'single null'
    if n=='jj':return c['array'],err,'one array'
    if n=='dasel':return c['blank'],err,'extra blank lines'
    if n=='nu':return out[:-1],err,'missing last LF'
    if n=='jonq':
        if row['exit']:
            return (b'Error: Separator is not found, and chunk exceed the limit\n\n'
                    b'Context:\n  query: select n\n  jq_filter: None\n'),err,'chunk limit'
        return c['objects'],err,'one object per line'
    if n=='flatjsonl':
        note=f"flattening data...\nlines: {c['rows']}, keys: 1\n"
        return c['plain'],note.encode(),'progress stderr'+(' and unquoted string' if c['plain']!=out else '')
    raise ValueError((n,row['case']))

def inspect(data, records=ROOT):
    assert __debug__
    fixtures=observations(data)
    summary={}
    for key,path in [('pilot',ROOT),('interrupted',ROOT),('probes',records),('samples',records)]:
        if not (path/(key+'.jsonl')).is_file():continue
        types={}
        total=0
        for line in (path/(key+'.jsonl')).read_bytes().splitlines():
            r=json.loads(line)
            case=fixtures[r['case']]
            stdout,stderr,reason=streams(r,case)
            total+=1
            for k,b in [('stdout',stdout),('stderr',stderr)]:
                if digest(b)!=r[k]:raise ValueError((key,r['tool'],r['case'],k,reason,r[k],digest(b)))
            if stdout!=case['out']:
                baseline=case['out']
                index=next((i for i,(x,y) in enumerate(zip(stdout,baseline)) if x!=y),min(len(stdout),len(baseline)))
                assert index==r['first_difference']
            types[reason]=types.get(reason,0)+1
        summary[key]=dict(rows=total,streams=total*2,forms=types)
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    print(json.dumps(inspect(p.parse_args().data),indent=2))
