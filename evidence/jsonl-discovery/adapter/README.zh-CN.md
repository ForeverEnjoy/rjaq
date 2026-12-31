# 在 7b2ac61 上复现 #711

[English](README.md) | 简体中文

适配器测量 JSON 值的区间定位和串行 `.n` 求值。测量使用提交 `7b2ac61a3d27cb91eefd5c8cdd584465ee3c23a0` 的独立源码副本，保留原工作树和公开 CLI 的行为，不启动工作线程，不设结果队列，也不涉及修改解释器的方案。

与 55aea31 相比，测量驱动只改动了 `prepare.py`。它将源码固定到 7b2ac61，并将原有测量逻辑接入 CLI 新增的求值回调，保留求值错误分类和统一的退出处理。测量模块、计数逻辑、测试数据、检查和证明命令均保持不变。仅供测试的并行工作线程仍然关闭。

## 构建

在 Linux x86-64 上使用仓库固定的 Rattle 版本 `3237c1496bb7566637d2bacf51c67d8c984d4e56`。执行这些命令前，请按仓库说明配置好环境，完成带证明的 CLI 构建。该构建提供 Rattle、库接口、证明和经过检查的逻辑。将 `repo` 设为仓库路径，并为测试数据选择一个空目录。随附的生成器会写出本次测量使用的输入、预期输出和精确的偏移文件。最终的串行对照使用 0.19.0 Linux x86-64 发行版，其 SHA-256 为 649d7c5bd804411583295a50d10bdac29aca4d632bfb7d2eb65a86ddd3ded4b5。在适配器目录中执行以下命令。

```bash
repo=/absolute/path/to/rjaq
released_cli=/absolute/path/to/rjaq-linux-x86_64
fixtures=/absolute/path/to/data
python3 generate.py "$fixtures"
execroot=$(cd "$repo" && bazel info execution_root)
base="$execroot/bazel-out/k8-fastbuild/bin/external/rattle+"
export RATTLE_BIN="$base/rattle"
export RATTLE_LIBRARY="$base/library"
bash build.sh "$repo"
python3 check.py "$fixtures" --reference "$released_cli" --json checks.json
python3 calibrate.py "$fixtures"
python3 verdict.py "$execroot" plain count --threads 4
python3 check.py "$fixtures" --reference "$released_cli" --verdict --json checks-verdict.json
sha256sum plain count plain.verdict count.verdict
```

`build.sh` 仅导出指定提交的 `src` 和 `proofs` 目录，使用的命令是 `git archive`。`prepare.py` 安装测量驱动和两个读取器适配模块。`instrument.py` 只在 count 副本中加入计数器。生成的两个补丁（`plain.patch` 和 `count.patch`）都可以通过 `git apply` 单独应用到基线源码的新副本。`build.sh` 使用 `rattle build --unproved -O3` 快速生成名为 `plain` 和 `count` 的开发版二进制文件。

`verdict.py` 使用同一批源码，依次运行固定版本的 `bodies`、`theorem` 和 `verdict -O3`。它沿用二进制构建规则中的依赖顺序和选项，读取 `logic.tsv` 记录的逻辑库路径，并使用已有的库定理。每种构建都使用独立的新临时目录。这几步均未使用 `--trial`、`--only` 或 `--unproved`。可执行文件 `plain.verdict` 和 `count.verdict` 由 verdict 步骤直接生成。每种构建的 `*-verdict.json` 都记录了源码摘要、命令、退出码、日志哈希和产物哈希。`equal` 字段表示开发版二进制文件与单独编译的 verdict 产物是否相同。两种编译方式可能生成不同的字节序列，请以实际测量的可执行文件自身的 SHA-256 为准。verdict 检查适配后程序的 Rattle 证明义务。计数器的定义和测量结果的解释还需通过下文的独立检查。

## 运行

```text
./plain.verdict discover|evaluate|serial FILE WINDOW STATS_JSON|- [TRACE_TSV|-] [READ_WIDTH]
./count.verdict discover|evaluate|serial FILE WINDOW STATS_JSON|- [TRACE_TSV|-] [READ_WIDTH]
```

使用 plain 版本测量实际耗时和峰值 RSS，另行运行 count 版本统计计数。输入、统计结果和区间轨迹应分别使用不同的文件。将某个附加输出的文件名设为短横线即可停用该输出。`WINDOW` 表示区间读取器固定的字节预算，主要测量中设为 524288。默认读取宽度为零，表示不限制单次读取的大小。正数宽度会限制同一文件描述符每次读取的字节数，便于测试缓冲区边界。可选的轨迹文件不含表头。每个 Ready 结果写出 `number<TAB>start<TAB>end<LF>`，记录编号从一开始，字节区间从零开始，包含起点、不含终点。计时前请关闭轨迹输出。

各模式都打开一个普通文件，编译相同的 `.n` 查询，并启用紧凑输出和结构化错误。适配器要求使用 JSON 路径执行计划。进程级耗时包括初始化、打开文件和写出所请求的附加输出。

* `discover` 调用实际的 `JsonRanges::next`，并立即提交每个已就绪区间。区间读取器使用 `Reader::next(false, Keep::Skip)`。已就绪区间不会被重新解析，也不会输出其中的值。遇到 `Step::Serial` 时提前停止，退出码为 42，并设置 `fallback=true`。比较整文件的测量结果时应排除只扫描了部分输入的运行。
* `evaluate` 借用每个已就绪区间的字节，在完整切片上调用 `Reader::next(false, Keep::path(keys, None))`，再通过 `Program::apply` 执行编译后的表达式，使用常规紧凑格式输出。只有输出成功后才会提交区间。遇到 `Step::Serial` 时，实际的 `into_serial` 会从上次提交的结束位置恢复。`Stream::read_path` 决定报告哪个输入错误并记录其位置。无效区间不会发布。
* `serial` 跳过区间定位，从输入开头使用 `Stream::read_path`，求值器保持一致。另行执行 CLI 命令 `-c --json-errors .n FILE`，核对标准输出、标准错误和退出码。完整切片和缓冲流的读取边界可能落在键或数字的不同位置。

适配器只保留一个待处理区间，使用单个运行时和选定的路径执行计划，直接调用求值器。测量范围不包括公开 CLI 的参数解析、任意查询、通用流水线调度或多工作线程执行。仅定位区间时，即使某条语法有效的记录会导致 `.n` 求值失败，也会跳过求值。

## 计数口径

`ready` 和 `committed` 分别统计已扫描就绪和已提交的区间数。`committed_end` 是最后一个可以安全恢复的字节偏移。`range_bytes` 汇总各值的字节宽度，不含记录间分隔符。`largest` 表示最大就绪区间的字节数。`evaluated` 统计成功求值的就绪区间数，`serial_rows` 统计串行求值成功的记录数。`fallback` 记录是否遇到 `Step::Serial`。

plain 版本的 `discovery`、`evaluation` 和 `serial` 字段均为 null。count 版本按三个阶段分别累计读取器事件。即使外层记录随后解析失败，内部已成功的事件仍计入该阶段。回退后的再次解析只计入 `serial`。计数覆盖整个运行过程，因此遇到重复键时，先前计入的值可能随后被丢弃。这里统计的是源码层面的事件，编译器是否消除了临时值或使用寄存器都不会改变计数含义。

| 字段 | 含义 |
| --- | --- |
| `value_returns`、`skip_returns` | `Reader::value` 成功返回的次数，以及其中使用 `Keep::Skip` 的次数。带引号的键采用单独的解析路径。按完整值解析的 XJON 键计入此处。 |
| `inline_scalars`、`skip_inline_scalars` | 分别统计全部模式和跳过模式中返回的整数、布尔值、浮点数及字面量 null。`fast_ints` 统计调用 `integer_prefix` 后直接返回整数的次数。`skip_numbers` 统计跳过数字时走慢路径并返回 null 占位符的次数。 |
| `null_returns`、`literal_nulls` | 前者包含所有返回的 null，包括占位符。后者只统计成功解析的 JSON `null` 字面量。 |
| `materialized_values` | 累加 `objects`、`arrays`、`maps`、`text_values`（UTF-8 或原始文本）、`byte_values`、`number_strings`（大整数或十进制数）和 `key_strings`。每个完成构造并返回的容器或拥有自身数据的载荷计一次。跳过 XJON 字节串时返回的空包装值另计入 `skip_byte_wrappers`。 |
| `materialized_bytes` | 累加 `value_bytes + key_bytes`，即文本、字节串、数字原文和带引号的键的载荷长度。空容器的载荷字节数为零。这里不计入向量容量、容器管理信息、分配器开销、固定大小的区间窗口、求值器克隆和输出缓冲区。这个指标无法反映分配总量或存活内存峰值。 |
| `quoted_keys`、`key_strings` | 成功读取带引号的键的次数，以及其中返回字符串或原始文本的次数。路径读取器可能克隆匹配的键，也可能对跨缓冲区或含转义的键进行解码。 |
| `skip_strings`、`skip_string_bytes` | 解码器完成跳过操作的次数（包括带引号的键），以及这些调用返回时解码器缓冲区长度之和。 |
| `skip_objects`、`skip_arrays` | 在跳过模式下完成解析的容器数。这些容器的返回值是占位符。 |
| `field_inserts`、`array_pushes`、`number_prefix_bytes` | 在本次执行的读取路径中，分别统计保留的对象成员插入次数、数组元素追加次数，以及重新填充缓冲区时复制的数字前缀字节数。 |

## 交叉验证

`check.py` 在两种构建上各用三种模式运行 27 种文件和配置组合。对执行求值的模式，它逐字节核对标准输出与标准错误，并核对退出码。它还逐字节核对 TSV 轨迹，检查游标和回退字段，并在扫描相同输入的模式之间比较区间定位计数。测试按偏移文件给出的区间，用 Python 的 JSON 解码器独立解析四组严格 JSON 数据。测量程序据此核对嵌套容器数、键数、标量数和字节数。

对照用例覆盖跨行输入、同行多值、读取宽度 1、2、3 和 7、跨缓冲区的 Unicode 转义、空输入、零字节窗口和超大记录。尾部格式错误的用例只输出 `1\n`，随后报告第 2 行字节偏移 17 的错误。如果前面的记录求值失败，会优先报告该错误。选中复合值的用例用于检查容器和载荷计数，XJON 字节串用例用于检查空包装值。

`calibrate.py` 为计数版构建一个临时开发副本，只额外应用 `all-control.patch` 中的一处改动。该副本在区间定位时使用 `Keep::All` 替换 `Keep::Skip`。对四组常规数据，它检查偏移是否保持不变，并对照独立解码结果核对已构造的值、保留的成员、键和载荷长度。这个刻意改动的副本只用于检查计数器的灵敏度，不参与计时或生产行为验证。
