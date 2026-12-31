"""Generate deterministic workloads, .n oracle output and exact byte ranges."""
from pathlib import Path
import hashlib, json, sys
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('data')
root.mkdir(parents=True,exist_ok=True)
def pack(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def emit(name,pairs,broken=False):
    data,out,trace=bytearray(),bytearray(),bytearray()
    count,maxrow=0,0
    for padding,row in pairs:
        count+=1
        data.extend(padding)
        start=len(data)
        data.extend(row)
        maxrow=max(maxrow,len(row))
        trace.extend(f'{count}\t{start}\t{len(data)}\n'.encode())
        answer=json.loads(row).get('n')
        out.extend(pack(answer)+b'\n')
    data.extend(b'\n')
    if broken:data.extend(b'{"n":2,"tail":[1,]}\n{"n":3}\n')
    for ext,b in [('jsonl',data),('out',out),('tsv',trace)]:
        path=root/(name+'.'+ext)
        if path.exists():assert b==path.read_bytes()
        else:path.write_bytes(b)
    return dict(rows=count,bytes=len(data),largest=maxrow,input=sha(data),output=sha(out),output_bytes=len(out),ranges=sha(trace))
def cases(name):
    for i in range(dict(small=196608,discarded=32,nested=1024,selected=32)[name]):
        if name=='small':yield dict(n=i,x=i%7)
        elif name=='nested':yield dict(n=i,tail=[dict(a=['x'*32, j, True, None, {'more':[0,1,2]}]) for j in range(56)])
        else:
            text=chr(65+i%26)*131072
            if name=='discarded':yield dict(n=i,tail=text)
            else:yield dict(n=text,tail=i)
info={}
for key in ('small','discarded','nested','selected'):
    info[key]=emit(key,((b'\n'if i else b'',pack(x))for i,x in enumerate(cases(key))))
info['tail-error']=emit('tail-error',[(b'',b'{"n":1}')],True)
info['spacing']=emit('spacing',[(b' \t',b'{\n "x": [1, 2],\n "n": 2\n}'),(b' ',b'{"n":3}'),(b'\t',b'{"n":"\\u96ea"}'),
                                  (b'\r\n',b'{"x":{"n":4}}'), (b'\n',b'{"n":-77,"n":0}'),(b' ',b'{"\\u006e":false}')])
info['escape']=emit('escape',[(b'',b'{"n":0}'),(b'\n',b'{"tail":"'+b'x'*(65535-17)+b'\\u0022","n":1}'),
                                  (b'\t',b'{"n":"abc\\ud83d\\ude80z","tail":[2]}')])
assert (root/'escape.jsonl').read_bytes()[65535:65541]==b'\\u0022'
info['outlier']=emit('outlier',[(b'',b'{"n":8}'),(b'\n',pack(dict(n=9,x='X'*524288))),(b'\n',b'{"n":10}')])
info['empty']=emit('empty',[])
(root/'files.json').write_text(json.dumps(info,indent=2)+'\n')
for name,v in info.items():print(name,v['rows'],v['bytes'],v['largest'],v['output_bytes'])
