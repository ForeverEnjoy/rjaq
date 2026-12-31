"""Render reproducible public comparison tables from the verified measurements."""
import json,sys
from pathlib import Path
from profiles import profiles,FILES
from verify import verify

ROOT=Path(__file__).resolve().parent

def table(results,zh=False):
    archive=json.loads((ROOT/'programs.json').read_bytes())
    programs=archive['programs']
    decisions={k:(cn if zh else en) for k,en,cn in (r.split('\t') for r in (ROOT/'decisions.tsv').read_text().splitlines())}
    assert set(decisions)==set(profiles())
    lines=[]
    add=lines.append
    add('# 四组普通文件上的 .n 对照结果' if zh else '# Projecting .n from four regular files')
    add('')
    add('[English](comparison.md) | 简体中文' if zh else 'English | [简体中文](comparison.zh-CN.md)')
    add('')
    if zh:
        add(f"2026-12-31。{results['tools']} 个正式版程序共 {results['probes']} 个组合。"
            f"{results['eligible']} 个通过资格检查，{results['accepted']} 个通过预热及五轮测量。")
        add('')
        add('每格为五次墙钟时间中位数（毫秒）和五次峰值 RSS 的中位数（MiB）。'
            '每条命令固定在同一逻辑 CPU，包含启动和输出。输入均为合法 JSONL，'
            '这些命令行数据无法单独衡量分块定位、值构造或错误处理。不同调用组分开报告。')
    else:
        add(f"2026-12-31. {results['tools']} released programs, {results['probes']} tool and file combinations. "
            f"{results['eligible']} passed screening and {results['accepted']} matched in the warm-up and all five rounds.")
        add('')
        add('Each cell gives median wall time in milliseconds / median peak RSS in MiB over five runs. '
            'The same logical CPU ran each command, including launch and output. These are end-to-end CLI observations on valid JSONL. '
            'They cannot isolate range discovery, value construction or error handling. Command families are shown separately.')
    add('')
    add(('表中链接指向上游文档。' if zh else 'Tool links point to upstream documentation. ')+
        ('发行来源和精确版本见 [程序清单](programs.json)。' if zh else 'See [program identities](programs.json) for the releases and exact versions.'))
    add('')
    labels={'identical':('Identical arguments, `-c .n FILE`','相同参数 `-c .n FILE`'),
            'native-file':('Native commands with a file argument','传入文件名的原生命令'),
            'native-stdin':('Native commands with regular-file stdin','标准输入重定向到普通文件的原生命令')}
    for group,title in labels.items():
        names=[n for n,v in profiles().items() if v['group']==group]
        add('## '+title[int(zh)])
        add('')
        add('| 工具 | 短记录 | 丢弃大字段 | 跳过嵌套 | 选中大字段 | 依据与范围 |' if zh else
            '| Tool | Small rows | Discarded string | Skipped nesting | Selected string | Decision and scope |')
        add('| --- | ---: | ---: | ---: | ---: | --- |')
        for name in names:
            spec=programs[name]
            cells=[f"[{name}]({spec['documentation']})"]
            for case in FILES:
                stats=results['summary'][name][case]
                label=stats['result']
                if label=='match':value=f"{stats['wall_ns']/1e6:.3f} / {stats['peak_kib']/1024:.2f}"
                elif zh:value={'timeout':'超时','bytes':'字节不符','stderr':'标准错误流非空','RSS limit':'内存超限',
                               'unstable':'结果不稳定'}.get(label,label.replace('exit ','退出码 '))
                else:value={'bytes':'different bytes','stderr':'stderr output'}.get(label,label)
                cells.append(value)
            cells.append(decisions[name])
            add('| '+' | '.join(cells)+' |')
        add('')
    add('## 所有输入均排除的工具' if zh else '## Excluded from every case')
    add('')
    exclusions={'jqp':'交互式 jq 编辑器。','jless':'交互式文档浏览器。','gron':'输出路径赋值，还需额外的选择和重建。','jsonl-cli':'没有 GitHub 正式发行包。仅源码实现未纳入正式版对照。'}
    for name,item in archive['excluded'].items():
        add(f"- [{name}]({item['documentation']}) · [release]({item['release']}) · "+(exclusions[name] if zh else item['reason']))
    add('')
    add('## 先导试验与命令调整' if zh else '## Pilot and revised commands')
    add('')
    if zh:
        add('先导试验共 136 项，92 项精确匹配。正式筛查重新执行全部组合。'
            'fq 从逐行调用 fromjson 改为内置 JSONL 解码器，解决短记录超时。'
            'Nushell 改用逐行打印，保留最后的换行。sq 改为单列文本和 json_quote，保留字符串引号。'
            'jonq 原来输出对象，改用原始投影后，丢弃大字段与跳过嵌套两组通过。短记录和选中大字段仍然触发分块限制。')
    else:
        add('The pilot matched 92 of 136 combinations. The formal screen ran all combinations again. '
            'fq switched from per-line fromjson to the JSONL decoder after a short-row timeout. '
            'Nushell switched from joining lines to printing each row to preserve the final newline. '
            'sq used a text column with json_quote to preserve quotes. jonq originally wrapped selected values in objects. '
            'Raw projection passed the discarded and nested cases. Small and selected still hit its chunk limit.')
    return '\n'.join(lines)+'\n'

if __name__=='__main__':
    print(table(verify(),'--zh' in sys.argv),end='')
