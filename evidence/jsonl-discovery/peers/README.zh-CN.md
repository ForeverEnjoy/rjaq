# [rjaq #711](https://github.com/Constantine3/rjaq/issues/711) 的 JSONL 字段提取对照

[English](README.md) · [对照结果](comparison.zh-CN.md) · [程序清单](programs.json) · [原始样本](samples.jsonl)

这组补充测试让正式版 CLI 和其他已发布的工具读取相同的四份普通文件，逐字节核对 `.n` 的最终输出。仅凭命令行耗时无法判断范围读取器构造了多少个值。另一个开发版驱动程序专门统计这些值的数量。

## 离线重算结果

在本文件所在目录中使用 Python 3.11 或更高版本运行以下命令，无需下载任何被测工具。第一条命令按校验清单核对解压后的文件。新生成的输入和输出都保存在临时目录中。

```sh
sha256sum -c SHA256SUMS
scratch=$(mktemp -d)
python3 -B generate.py "$scratch/data"
python3 -B verify.py --data "$scratch/data" > "$scratch/summary.json"
cmp summary.json "$scratch/summary.json"
python3 -B framing.py "$scratch/data" > "$scratch/framing.json"
cmp framing.json "$scratch/framing.json"
python3 -B present.py > "$scratch/comparison.md"
cmp comparison.md "$scratch/comparison.md"
python3 -B present.py --zh > "$scratch/comparison.zh-CN.md"
cmp comparison.zh-CN.md "$scratch/comparison.zh-CN.md"
```

这组对照与驱动程序的检查共用 `generate.py`，这里只用到 `small`、`discarded`、`nested` 和 `selected`。第一份文件包含 196,608 条短记录。丢弃大字段和选中大字段的两个用例各有 32 行，每行都含一个 128 KiB 的 ASCII 字段。嵌套用例有 1,024 行，目标字段之后是包含多种类型的数组。独立的校验程序逐行解析输入，将选中的整数或字符串序列化，并在每个值后加一个换行符（LF）。采样程序在采样前后都会核对文件摘要，并逐字节检查预期输出。

`verify.py` 按固定随机种子（seed-711）还原执行顺序，核对程序身份、筛查记录、退出状态、资源限制和全部六轮结果，再重新计算统计值。`framing.py` 根据输入和实际观察到的输出格式，重建每次运行的标准输出和标准错误流，包括与预期不符的结果、超时前已写出的部分内容以及报错信息。脚本会核对字节数和 SHA-256，遇到差异时还会核对首个不同字节的偏移量。

## 测量方法和纳入条件

- `run.json` 记录 UTC 时间、硬件、CPU 亲和性、环境、命令和摘要。每次运行都绑定到单个逻辑 CPU。对同一用例，所有程序读取同一份普通文件，每次运行都使用新的临时目录。输入文件通过命令行参数传入，或直接把普通文件的描述符接到标准输入。测试没有通过管道传送输入，也没有改写程序输出。
- `probes.jsonl` 记录了全部 136 个程序与文件组合的筛查结果。程序必须正常退出，退出码为零，标准错误流为空，且标准输出与预期逐字节一致。正式测试使用独立的随机数生成器，每轮都重新打乱顺序。第 0 轮用于预热。只有六轮全部通过，后五轮的数据才纳入统计。未通过筛查或复核的组合不会在表中列出耗时。
- `meter.py` 在启动 prlimit 和 GNU time 前调用 `time.monotonic_ns()` 开始计时，等进程退出后停止计时。标准输出和标准错误流分别写入两个普通文件。计算摘要和校验结果都在计时结束后进行。GNU time 通过 `%M %I %O` 报告峰值 RSS（KiB）及文件系统的输入和输出计数。计数也包含写出结果的操作，无法单独反映临时文件的读写量。每次运行限时 120 秒，内存上限为 4 GiB。监控程序每隔 50 ms 检查一次 GNU time 的直接子进程，进程退出时还会核对峰值 RSS。若进程被强制停止，GNU time 可能无法生成最终报告。
- 计时器只由 `paths["time"]` 指定。`identity.files` 在筛查前和最后一次测量结束后各核对一次该文件的 SHA-256。`meter.trial` 从同一字段解析出实际路径并直接执行该文件。固定在 `meter.py` 中的摘要也记录在 `run.json` 和 `support.json` 中。程序不会通过 PATH 查找计时器。
- 独立监控程序通过 Linux procfs 核对运行中的 GNU time 可执行文件。`timer-screen.json` 记录了预热前筛查阶段的一次核对。`timer_observer.py` 在预热期间启动，在各轮运行中抽查 GNU time 进程，并在采样程序结束时复核传入的路径和实际解析到的文件。`timer-observed.json` 记录了每次抽查的两个路径是否指向同一文件，以及文件摘要是否一致。即便没有这项独立抽查，采样程序本身也会核验计时器。
- `pilot.jsonl` 中的 136 次先导试验使用 `pilot-profiles.json` 和 `pilot-meter.py`。由于内核没有提供 task/children 接口，先导试验只能在 GNU time 返回时检查 RSS。正式计时程序增加了按进程组查找子进程的办法。另一次资格筛查在完成 32 项检查后收到 SIGTERM 信号而中断。已完成的记录保存在 `interrupted.jsonl` 中，中断时仍在执行的命令没有完整的观测结果。正式筛查从第一个组合重新开始。两份预备记录均未计入报告中的中位数。

## 工具清单和重新测量

本次调研更新于 2026-12-31。`programs.json` 记录发布版本、准确的标签和提交、实际观察到的版本、发布产物及文档的摘要，以及适用时加载器所依赖的库。核对版本时使用各项目的最新稳定版链接或 npm 上最新的软件包元数据。`support.json` 补充了归档包内的文件、运行时标识，以及与上游文档核对过的 Git blob ID。其中也包含 jello 发布版单独提供的 README。rjaq 的摘要已与发布产物及安装公式核对。缺失的 ELF 构建 ID 保留为 null。脚本入口由脚本摘要和运行时元数据共同标识。`package.json` 和 `package-lock.json` 记录了两个 npm 命令及其直接和间接依赖。

要在 Linux 上重新测量，请先在本地备齐清单中的二进制文件和依赖。复制一份仅供本地使用的 `paths.example.json`，填入各文件的绝对路径，包括 GNU time 可执行文件解析后的实际路径。将公式路径设为已核对的发布版安装公式的路径，为加载器提供摘要与记录一致的库。Polars 使用两个固定版本的 wheel 包中的文件。jonq 使用已记录的 Python 启动脚本。将它和 jq 可执行文件放在同一个 bin/ 目录下，wheel 包的内容放在与 bin/ 同级的 site/ 目录下。对于两个 Node 命令，用 npm ci 安装锁定的依赖，并禁用生命周期脚本。采样程序本身不会下载工具，还会通过 libseccomp 禁止创建套接字和对外建立连接。

```sh
python3 -B run.py "$private_paths" "$scratch/data" "$scratch/results" "$cpu"
```

请使用新的输出目录或现有的空目录。原有的公开数据和汇总结果会保持不变。程序会核对启动时加载的库和解释器，以确认实际测试的运行环境。若改用其他运行环境，需要另行记录证据。
