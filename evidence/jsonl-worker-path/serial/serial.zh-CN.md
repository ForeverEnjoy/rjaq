# 哪些 JSONL 调用进入了串行记录循环？

[English](serial.md) · 简体中文

2026-12-31 的[工作线程字段路径独立复测](https://github.com/Constantine3/rjaq/issues/871#issuecomment-8261764327)采用了 [#867](https://github.com/Constantine3/rjaq/pull/867) 的改动。前一轮保留独立的程序身份和观测。复测双方使用相同的 `serial_records` 源码、工作线程协调逻辑和 CLI 表空间预留。仅候选版在工作线程切片内投影非空对象路径。

## 怎样读对照结果

[loops.jsonl](loops.jsonl) 的首行记录提交、源码树、工具链和程序的 SHA-256 摘要。每条命令都将已验证 CLI 与同一源码单独编译的观测程序对比。CLI 与各自的 `.verdict` 逐字节一致。观测程序以 `--unproved` 链接，表空间均为 192 MiB。计时期间均未使用跟踪或插桩。

[observe_source.py](observe_source.py) 只改动临时导出的 `src/` 副本。观测程序仍调用 `parallel::execute`，保留真实的线程和文件限制。脚本统计进入 `serial_records` 的次数、尝试读取的次数、成功读取后的访问次数、完成访问的次数、EOF、读取错误与访问错误。另记录 `Program::execute_stream` 的调用及实际执行策略、`JsonRanges::into_serial`、停止工作线程的请求次数，以及回收线程后的工作池统计。先从 stderr 分离观测消息，再逐字节核对剩余诊断。已验证 CLI 另用 `strace` 独立统计成功启动与退出的线程数。它无法观察 Rattle 内部函数调用。

`loop.events` 数组按顺序记录工作池汇总、流转换、流执行与最终计数。`pool.scheduled - pool.committed` 表示已分派给工作线程、但尚未由协调线程提交的记录数。发生交接时，该差必须等于 `resume.pending`，也就是实际待处理的记录范围数。其中既包含已求值的记录，也包含尚未开始处理的记录。`pool.evaluated - pool.committed` 只统计已求值却未提交的部分，可能随调度变化。正常结束也会停止工作线程，单看停止次数无法判断撤销量。

## 六组计时输入对应的路径

表格各线程请求列的数字表示**一次独立、未计时的运行**中 `serial_records` 调用访问回调的次数。正数表示该循环进入了一次。横线表示没有进入循环。两版结果相同。[完整表格](loops.tsv) 分列循环调用、尝试读取和访问次数，也涵盖进入循环但未读到有效记录的情形。

| 输入 | 默认 | 1 | 2 | 4 | 8 | 串行阶段从何处开始 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `wide` | 8192 | 8192 | — | — | 7889 | 8 线程提交 303 条后输入窗口已满 |
| `events` | 40000 | 40000 | — | — | — | 仅默认及 1 |
| `whole` | 40000 | 40000 | 39977 | 39989 | 39995 | 分别提交 23、11、5 条后触及回复预算 |
| `short` | 16384 | 16384 | — | — | — | 仅默认及 1 |
| `skew` | 8192 | 8192 | — | — | 7819 | 8 线程提交 373 条后输入窗口已满 |
| `oversize` | 8192 | 8192 | 4096 | 4096 | 4096 | 第 4097 条因窗口限制交接 |

每版 30 次调用中，12 次直接串行，8 次交接给本循环，10 次完全由工作线程处理。循环共进入 20 次，尝试读取 389,897 次，访问并完成 389,877 条记录，遇到 EOF 共 20 次。协调线程按序提交了工作线程的 214,923 条结果，合计处理全部 604,800 条输入。特别是**四个工作线程**下，`wide` 和 `events` 均未进入新提取的循环。`whole` 和 `oversize` 进入循环处理后缀。固定路径的串行阶段使用 `path` 策略，两个恒等对照使用 `records` 策略。

交给工作线程的 215,780 条记录中有 857 条在交接时尚未提交。它们全部来自 `whole`。在 2、4、8 个工作线程下，交接时待处理的记录范围分别有 105、245、507 个。这 857 条记录中，基线已提前求值 74 条，候选提前求值 77 条，这一差异没有改变提交前缀。因输入窗口交接的用例没有待处理范围。每版启动的 84 个工作线程均已停止并回收。带缓冲的串行流从最后一个已提交值之后、该行 LF 之前继续读取。交接后，循环在工作线程全部回收后才开始执行。

## 工作线程的其他退出方式

另用九组补充输入测试相同的五种请求。加上主输入，每个程序共调用 75 次。每次正式 CLI 调用都对应一次观测程序调用。相同命令在两版正式 CLI 和观测程序上的输出字节、诊断和退出状态一致。每版 CLI 成功 55 次，以状态 5 退出 10 次，以状态 141 退出 10 次。每版正式 CLI 启动 182 个线程，计入 75 个主线程后共记录 257 次退出。每版 75 次调用中，循环共进入 54 次，发生 23 次流转换。两版执行路径和已提交前缀也一致。活跃线程数与提前求值量可能随调度变化。

- `tiny` 和 `stdin` 分别用普通小文件与管道传递相同的三条记录，所有请求都直接进入循环。`stale` 覆盖带转义的重复祖先。启用工作线程后提交全部 258 条，无交接。
- 按序提交 256 条后，`bad` 交回一条坏记录。循环首次读取即失败，访问次数为零。`wrong` 首次读取成功，但首次访问遇到类型错误的祖先而失败。两者均未访问后续有效行，都以状态 5 退出。`budget` 的目标字符串超出回复预算，循环完成最后两次访问。
- 发生交接并不一定进入 `serial_records`。`direct` 使用 `select(.ok) | .n` 选取长 98,304 字节的字符串。在 2、4、8 个工作线程下，提交 256 条后触及回复预算。`Program::execute_stream` 通过 `Plan::Direct` 处理两行，未进入新提取的循环。
- 在 2、4、8 个工作线程下，`closed` 的 stdout 读端在启动前已关闭。首次按序写入失败，未发生流转换。`closed_tail` 的首条记录超出回复预算，将四个待处理范围交还串行流。循环在首次访问时失败。两者都返回 141 且无诊断，两种测试均没有读端接收输出。

## 复核证据

使用可写的临时目录。`s` 设为本目录的绝对路径，内含原始 [fixtures.py](fixtures.py) 和 [worker_probe.py](worker_probe.py)。[loop_probe.py](loop_probe.py) 重新生成输入，核对探针脚本源码摘要，重建参数与预期记录边界，发现缺行、多行或记录不符即拒绝。离线复核无需 CLI 或网络。

```sh
set -eu
scratch=$(mktemp -d)
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
(cd "$scratch" && python3 -IBS "$s/loop_probe.py" "$s" --verify "$s/loops.jsonl" > paths.tsv)
cmp "$s/loops.tsv" "$scratch/paths.tsv"
```

实际复跑时，请使用包含 #866 合并提交的临时克隆。重建脚本核对两份源码的树标识，再生成供本地回放使用的提交标识。`before` 和 `after` 分别指向已验证 CLI，各自带有匹配的 `.verdict`。`RATTLE` 和 `RATTLE_LIB` 分别指向相应的 Linux x86-64 Rattle 编译器和库目录。[build_observer.sh](build_observer.sh) 将每个提交导出到新的临时路径，依次构建两个观测程序，保持检出目录不变。需要 Python 3.11 或更新版本、`strace`、不受限的进程地址空间和数据段，以及至少八个可用逻辑 CPU。按本机条件替换记录中的 CPU 编号。对比前须确认两份 CLI 摘要与归档首行一致。观测程序使用正常的公开命令行及实际 CPU 数量检查，未使用测试适配器。30 秒超时用于发现卡死。

```sh
python3 -IBS "$s/../revisions/recreate.py" "$repo" --local-ids > "$scratch/ids"
set -- $(awk '$1 ~ /^repeat-/ {print $3}' "$scratch/ids")
sha256sum "$before" "$after"
bash "$s/build_observer.sh" "$repo" "$1" "$scratch/base"
bash "$s/build_observer.sh" "$repo" "$2" "$scratch/candidate"
(cd "$scratch" && taskset -c 16-25 python3 -IBS "$s/loop_probe.py" "$s" \
    --observer "$scratch/base" "$scratch/candidate" --cli "$before" "$after" > replay.jsonl)
(cd "$scratch" && python3 -IBS "$s/loop_probe.py" "$s" --verify replay.jsonl > replay.tsv)
```
