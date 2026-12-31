# JSONL 工作线程读取了什么，在哪里恢复串行执行

[English](method.md) · 简体中文

2026-12-31 在 Linux x86-64 上复核了[工作线程的字段路径方案](https://github.com/Constantine3/rjaq/issues/871)。两份开发版 CLI 的输出、诊断和退出状态在所有受检用例上均一致。四线程运行两组嵌套路径输入时，候选版每行只保留两个对象成员。**两版恢复串行执行的位置完全相同**，其中也包括有效输入。这些对照用于解释实现差异。是否更换读取器另看[配对实验](https://github.com/Constantine3/rjaq/issues/870)。

## 源码与范围

[commits](commits) 依次列出基线提交、基线源码树、候选提交与候选源码树。[probes.jsonl](probes.jsonl) 和 [stream.jsonl](stream.jsonl) 的首行记录 CLI 与测试程序的 SHA-256。两个未经插桩的 CLI 分别与自己的 `.verdict` 逐字节相同。双方都使用 [#865](https://github.com/Constantine3/rjaq/pull/865) 的求值器，并按 [#866](https://github.com/Constantine3/rjaq/pull/866) 为 CLI 预留 192 MiB 表空间。实验基线早于 [#866 的最终合并](https://github.com/Constantine3/rjaq/commit/0d7d06eb0a364dbdf86526e3bd5e9264428acf69)。与该合并提交对比，差异涉及 24 个文件，涵盖贡献说明、模板、论文、文档检查及相应测试。解释器、构建输入、证明、工作线程适配器、CLI 回归文件和采样程序一致。若这些输入有变，需重测受影响的部分。

候选方案在记录范围已确定后，对单条有界切片使用 `Keep::path`。丢弃的字段仍要完整校验。保留外层记录与目标子树后，继续用 `eval::fixed_path` 求值。祖先类型有误时，须把原值交给求值器。`Query::projection` 的 `selected` 合约验证仅当查询为非空 `Query::Path` 时才返回原始键序列。证明范围不含解析器等价或端到端结果。恒等、筛选、重复、溢写、未支持表达式、记录范围发现和串行读取逻辑均保持原状。

## 输入与调度

[fixtures.py](fixtures.py) 生成紧凑 UTF-8 JSONL，每行以一个 LF 结尾。以从零开始的行号 `i` 独立计算标量答案 `(37 * i) % 4093`。[fixtures.json](fixtures.json) 记录字节数和摘要。查询 `-c .usage.total_tokens` 时，`events` 复用 #870 的 40,000 行。`wide` 共 8,192 行，每行把 `message` 换成含 32 个对象的数组，每个对象有 `tag`、`ok` 和 20 字节的 `name`。输入 SHA-256 为 `962bdb2309c6931bdef23a74900a9141281942e3c092fee3eec2d133e7d26387`。另外两组各 8,192 行。`skew` 从第零行起每隔 1,024 行换成 384 KiB 字符串，`oversize` 在索引 4,096 处换成 512 KiB 字符串。`-c .` 的整行对照中，`whole` 复用 `events`，`short` 含 16,384 行 `{"n":i}`。

[worker_probe.py](worker_probe.py) 将每组输入写成单个普通文件 `events.jsonl`。下表十组用例在两份 CLI 上分别用默认设置和 `--threads` 1、2、4、8 运行。脚本用独立预期字节校验基线串行输出，再逐字节对比所有运行的 stdout、stderr 和退出状态。100 份 Linux `strace` 日志中，五种设置分别成功启动 0、0、2、4、8 个 `CLONE_THREAD` 线程，总计启动 280 次，计入主线程共退出 380 次。启动次数无法说明各线程实际完成了多少工作。

[probe_build.sh](probe_build.sh) 调用 [probe_source.py](probe_source.py) 修改临时源码副本，以 `-O3 --whole-program` 和相同的表空间预留，单独链接未经证明的 `--tests` 适配器。每次 `probe` 强制使用 1、2、4、8 个工作线程之一，每批最多 64 条。**公开 CLI 的单线程请求仍走串行路径。** 每次回放都检查启动与回收、活跃线程、占用槽位、最大回复预留、输出字节、恢复串行的原因和位置。两版还各运行一次 `late`，在 `skew` 上将批大小设为一条，推迟首批直到后续槽位回复。两版均有四个活跃工作线程，按序提交全部 8,192 行。

## 回退与对象构造

每格为已提交记录数及对应的字节偏移。偏移指向最后一个已提交值之后、该行 LF 之前。横线表示所有记录均由工作线程处理并提交。两份构建结果相同。

| 用例 | 原因 | 强制 1 | 2 | 4 | 8 |
| --- | --- | ---: | ---: | ---: | ---: |
| `events`、`short`、`stale` | none | — | — | — | — |
| `wide` | window | — | — | — | 303 / 523248 |
| `skew` | window | — | — | — | 373 / 524117 |
| `oversize` | window | 4096 / 1448960 | 4096 / 1448960 | 4096 / 1448960 | 4096 / 1448960 |
| `whole` | budget | 46 / 16073 | 23 / 8015 | 11 / 3815 | 5 / 1730 |
| `bad` | window | 256 / 69128 | 256 / 69128 | 256 / 69128 | 256 / 69128 |
| `wrong` | evaluation | 256 / 69128 | 256 / 69128 | 256 / 69128 | 256 / 69128 |
| `budget` | budget | 256 / 69128 | 256 / 69128 | 256 / 69128 | 256 / 69128 |

每版常规适配器回放 40 次，回退 22 次。输入窗口、输出预算、求值分别占 10、8、4 次。只看 2、4、8 线程时是 30 次中回退 17 次，其中六组大输入是 18 次中回退 8 次。这些次数仅来自适配器，不能据此推算计时运行的回退频率。

即使每行都能单独放入窗口，首轮 8 × 64 条记录连同分隔符仍可能耗尽 512 KiB 输入窗口。另有 512 KiB 待提交输出预算，由工作线程均分。紧凑对象在打印前预留 `32 * slice_bytes + 16`，因此 `whole` 很早就恢复串行。四线程下基线和候选分别求值 35 行和 26 行，八线程下分别为 31 行和 43 行。提前求值的工作量随调度变化，两种情况下已提交的前缀均相同，因而不宜对比 `whole` 的累计构造量。

下表只统计四线程实际求值的切片。`oversize` 仅计并行处理的前缀。

| 用例 | 行数 | 成员写入次数，基线 → 候选 | 直接复制的字节数，基线 → 候选 |
| --- | ---: | ---: | ---: |
| `wide` | 8192 | 843776 → 16384 | 7962624 → 0 |
| `events` | 40000 | 280000 → 80000 | 12228890 → 0 |
| `skew` | 8192 | 57344 → 16384 | 5641093 → 0 |
| `oversize` | 4096 | 28672 → 8192 | 1248170 → 0 |
| `short` | 16384 | 16384 → 16384 | 16384 → 16384 |

仅在固定输入切片上计数。`member_writes` 统计保留的对象成员插入或替换次数，包括祖先。`span_bytes` 统计字符串解码器直接复制的未转义片段字节数。`large_bytes` 只计长度至少为 65,536 字节的片段，在 `skew` 上从 3,145,728 降至零。记录切分时的复制、从查询克隆的键、转义展开、分配和输出格式化均不计入。未转义片段计数为零时仍可能发生其他复制和分配。

## 错误与负对照

这些记录的诊断行号从 1 开始，行内字节偏移从 0 开始。最后四组使用 `.a.n`，在 256 条有效输出后、末条 17 前插入一行。`stale` 中的 `{"a":{"n":1},"\u0061":{"k":2}}` 得到 `null`。`bad` 在丢弃的数组里放入尾随逗号，记录范围发现停止，串行读取报告第 257 行、字节偏移 20。`wrong` 中后一个同名祖先为 `[1,2]`，按键索引失败。两种错误都只保留前 256 条结果并以状态 5 退出。`budget` 选中长 98,304 字节的字符串，即使只设一个工作线程也超出其编码预算。串行恢复后，该字符串和末条 17 各输出一次。

原生和 CLI 回归还覆盖祖先缺失、祖先值为 null、转义键、字节键、保留的容器及 XJON 值。[stale_probe.py](stale_probe.py) 运行已编译的变异程序。它在后一个同名祖先投影为空对象时跳过已有键的替换。另用三条记录验证，候选始终输出 `3\nnull\n17\n`。变异程序在 2、4、8 个工作线程下输出 `3\n1\n17\n`，默认设置和显式请求 1 个线程时仍正确。目标原生回归触发 `SIGILL`，独立的资格检查仍通过，测试运行器返回 50。CLI 回归在候选上通过，在变异程序上失败。[stale.json](stale.json) 保留两组输出和可执行文件摘要。

## 管道与写入失败

[stream_probe.py](stream_probe.py) 每版另测 280 次公开 CLI 调用，覆盖相同的五种线程请求，以及普通诊断和 `--json-errors`。[stream.jsonl](stream.jsonl) 还包含每版两次独立适配器观测。15 秒超时仅用于发现卡死。[首行延迟](https://github.com/Constantine3/rjaq/issues/709) 另行测量。小块读取和管道背压无法强制内核每次只写特定字节数。

- 100 次标准输入测试在分段写入时保持写端打开，分别使用默认缓冲和 `--unbuffered`。消费端每次读取一个字节。拆开 UTF-8 字符、未完成的丢弃字段及重复键中的转义序列后，在预期边界得到 `"雪"\nnull\n17\n`。`open_writer` 记录每次写入长度及下次写入前累计读到的输出字节数。60 次错误调用均在 EOF 前退出，只输出 `3\n`，状态为 5。
- 100 次普通文件调用覆盖五组短用例原文和末尾补空格至 65,536 字节的版本。两个语法错误均定位到第 2 行，字节偏移分别为 27 和 20。祖先类型有误仍报求值错误。
- 80 次输出端测试使用 8,192 条每条 48 字节的记录、在第 4,097 行额外加入 512 KiB 的版本及追加坏行的版本。stdout 管道填满 4,096 字节时，观测到的任务数依次为 1、1、3、5、9。先读 3 字节再读 5 字节，拼成首行。继续排空带坏行的输入时保留前 8,192 行，在第 8,193 行字节偏移 35 处报错。首行后关闭读端或启动前关闭读端，均得到状态 141 和空 stderr。`close` 只对已消费的八字节求摘要。将带坏行的用例输出到 `/dev/full`，优先报告 I/O 错误，状态为 2。
- 这些流式输入与主实验样本不同。四线程适配器在普通输入上提交 8,192 / 393215，在超长输入上于 4,096 / 196607 处恢复串行。最终均输出 65,536 字节。

## 已发布工具

[同行工具复核](https://github.com/Constantine3/rjaq/issues/296) 使用已发布的 rjaq 作为独立参照。[发布与文档核查](peers/latest.json) 覆盖 35 个程序和原有六个排除项，均与归档相符，包括安装配方固定的 rjaq 校验和清单。[另两个排除项](peers/inspection.json) 需要用户交互选择。仅移除了校验和下载跳转中的临时签名查询参数。[evidence.json](peers/evidence.json) 记录原始清单和公开清单的摘要。[样本行](peers/samples.jsonl) 保持原样。

[命令](peers/commands.py) 区分七组同参数命令、三组显式选项和 28 组原生等价命令。后者有四组用文件重定向至标准输入，分别为 `sq`、`dasel`、`ndjson-cli` 和 `jsonfilter`。qj 和 sjq 的线程选项只表示请求数，未对这些工具插桩验证实际调度。[复核程序](peers/survey.py) 使用四个不同的物理核、120 秒超时和 4 GiB RSS 上限。资源记录仅供排查。

[结果表](peers/comparison.tsv) 每格依次列文件和管道结果，另附[逐项判断](peers/decisions.tsv)和[计数](peers/counts.json)。608 组有效输入中，394 组完全匹配（`M`），154 组输出字节不同（`B`），56 组退出状态为 1（`X1`），四组有额外 stderr（`W`）。152 组错误输入中，只有已发布的 rjaq 在自身四组对照中完全匹配（`E`）。64 组保留预期前缀并报告错误（`P`），50 组以其他方式失败（`D`），34 组接受了错误输入（`S`）。

- jq、jaq、gojq 和 qj 遇到重复叶键返回 3，遇到重复祖先返回 `null`。两种坏行均保留 `3\n` 和状态 5，诊断内容有差异。qj 显式请求四线程时结果相同。gojq 的整行对象字段次序改变。
- sjq 对两组重复键均返回前一个值 1，且接受了两种坏行，分别输出 `3\n2\n17\n` 和 `3\n1\n17\n`，显式请求四线程时也如此。`--no-od` 恢复了首错前缀，重复键差异仍在。zq 读取文件时保留了首错前缀，从管道读取时还打印了坏行之后的 17。
- DuckDB SQL 拒绝两种重复键示例，却接受两种坏行。Polars 对两组重复键均返回 1，解析失败时丢失有效前缀。两者在六组大型有效输入上均匹配。

## 完整性与复现

[verify.py](peers/verify.py) 用种子 871 重建 38 组命令 × 两种输入方式 × 十组用例的顺序。脚本根据完整字节流摘要与长度、状态、stderr、管道送达量、输出完整性和资源限制，重新判断是否匹配。760 次初测全部保留。324 组大型有效输入的匹配项各复测一次，再次全部匹配。四组小对照仅测一次。脚本逐项核对 1,084 行记录，含按成功输出条件判断的全部 366 个初测不匹配项的详情。`jobs` 与 `streams` 索引从零开始，仅预览做截断。

配对实验另行检查归档完整性。每个区块重建 30 个组合的两侧随机顺序，包括每阶段的初始轮。必须恰有 `30 × 2 × (101 + 16) = 7020` 条观测，字节数与摘要正确，无尾随字节、缺行或多行。展开共用字段后须恢复原始文件摘要。两个初始轮都保留，仅在汇总时排除这两轮预先规定的预热。

各 shell 变量使用绝对路径。`p` 指向本目录，`repo` 指向包含归档采样程序的源码树，`scratch` 使用新目录。用 Python 3.11 或更高版本离线复核同行工具表格。

```sh
set -eu
scratch=$(mktemp -d)
(cd "$p" && sha256sum --quiet -c results.sha256 && sha256sum --quiet -c stream.sha256)
(cd "$p/peers" && sha256sum --quiet -c SHA256SUMS)
python3 -IBS "$p/peers/verify.py" "$repo" "$p/fixtures.py" "$p/peers" \
    > "$scratch/table.tsv" 2> "$scratch/counts.json"
cmp "$p/peers/comparison.tsv" "$scratch/table.tsv"
cmp "$p/peers/counts.json" "$scratch/counts.json"
```

运行 Linux 对照时，`before_src`、`after_src` 分别指向两份独立源码树，`before`、`after` 指向相应的已验证 CLI 文件。摘要应与探针首行相符。导出 `RATTLE` 指向固定的编译器，`RATTLE_LIB` 指向含 core、std 接口与七个库目标文件的目录，`RATTLE_HOME` 指向含 `rattle/bazel/harness/plain.rt` 的源码树。需要允许跟踪线程的 `strace`、procfs、4 KiB 页面、无限制的地址空间和数据段上限，以及至少八个可用逻辑 CPU。复现时按本机可用 CPU 替换记录中的编号。

```sh
cmp "$before" "$before.verdict"
cmp "$after" "$after.verdict"
sha256sum "$before" "$after"
python3 -IBS "$p/fixtures.py" "$scratch/data" > "$scratch/fixtures.json"
cmp "$p/fixtures.json" "$scratch/fixtures.json"
bash "$p/probe_build.sh" "$before_src" "$scratch/base-count" count
bash "$p/probe_build.sh" "$after_src" "$scratch/new-count" count
bash "$p/probe_build.sh" "$after_src" "$scratch/mutant" stale
taskset -c 20-29 python3 -IBS "$p/worker_probe.py" "$scratch/data" "$before" "$after" \
    "$scratch/base-count/replay" "$scratch/new-count/replay" \
    --traces "$scratch/traces" > "$scratch/probes.jsonl"
taskset -c 20-29 python3 -B "$p/stale_probe.py" "$after_src" "$scratch/mutant" "$after" \
    > "$scratch/stale.json"
(cd "$scratch" && taskset -c 0-11 python3 -IBS "$p/stream_probe.py" "$before" "$after" \
    "$scratch/base-count/replay" "$scratch/new-count/replay" > "$scratch/stream.jsonl")
```

重新复核时，按 `docs/benchmarks/jsonl-threads/peers/README.md` 准备固定的工具、Python 运行时、加载器、隔离环境及本地私有 `paths` 文件。[刷新脚本](peers/refresh.py) 访问上游服务。先检查版本或文档变化，再运行固定版本的离线复核。复核使用归档清单，变更后的清单需另存。

```sh
inventory="$repo/docs/benchmarks/jsonl-threads/peers/programs.json"
python3 -IBS "$p/peers/refresh.py" "$scratch/metadata" "$inventory" > "$scratch/refresh.json"
taskset -c 20,22,24,26 python3 -IBS "$p/peers/survey.py" "$paths" "$repo" \
    "$p/fixtures.py" "$scratch/replay"
```
