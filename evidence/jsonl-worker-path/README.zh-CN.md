# JSONL 工作线程只保留查询路径的配对实验

[English](README.md) · 简体中文

**[第 871 号议题](https://github.com/Constantine3/rjaq/issues/871) 建议保留现有读取器。** 在预先选定的四线程宽记录用例上，路径投影在原始试验中提高吞吐 0.70% 和 0.95%，独立复测提高 0.48% 和 0.42%。四组均未达到 5% 的目标。下面两张表列出主用例，各表标题链接到所有输入、线程数、绝对与相对变化、校准及逐项判断。

复测基线与 [第 867 号 PR 的合并提交](https://github.com/Constantine3/rjaq/commit/24dab82856d18eec38925e820236a2bc7608df76) 对应相同的 Git 源码树 `2d27aeff79c210b4819807d9ccccc076ca145b3c`。两版都包括其中的串行记录循环。归档保留了用于复现实验的候选补丁。

## [首次测量](original/cells.tsv)

| 组 | 吞吐中位数 MiB/s A → B | 变化 [配对区间] | 首行 P50 | 首行 P95 | 峰值 RSS 中位数 | 吞吐判定 |
| --- | ---: | ---: | --- | --- | --- | --- |
| AA1 | 101.789 → 101.555 | -0.230% [-1.473%, +0.707%] | -0.0133 ms (-0.25%) | -2.0953 ms (-24.91%) | -16 KiB (-0.45%) | 校准 |
| AA2 | 100.469 → 99.738 | -0.728% [-2.593%, +1.299%] | +0.1084 ms (+2.01%) | +1.0897 ms (+12.92%) | -56 KiB (-1.59%) | 校准 |
| AB1 | 103.232 → 103.954 | +0.699% [-0.041%, +1.704%] | -0.0569 ms (-1.07%), 范围内 | +1.3885 ms (+19.51%), 无定论 | -32 KiB (-0.92%), 范围内 | 未通过 |
| AB2 | 103.887 → 104.874 | +0.950% [+0.132%, +1.785%] | -0.0821 ms (-1.56%), 范围内 | -1.2618 ms (-16.16%), 无定论 | -20 KiB (-0.58%), 范围内 | 未通过 |

两组校准中，两侧的绝对差最大为 0.731 MiB/s、首行 P50 0.1084 ms、首行 P95 2.0953 ms 和峰值 RSS 中位数 56 KiB。

- AB1 的 30 种组合中，60 项在范围内，23 项无定论，7 项出现退化信号。涉及 `events.2` first_p95_ms、`events.8` first_p95_ms、`oversize.2` first_p95_ms、`short.1` first_p95_ms、`short.4` first_p95_ms、`whole.2` first_p95_ms、`wide.8` first_p95_ms。
- AB2 的 30 种组合中，61 项在范围内，29 项无定论，0 项出现退化信号。

两组对照均通过吞吐条件的组合有 `events.2`、`skew.2`、`oversize.2`。
没有组合在两轮都通过吞吐条件且所有延迟和内存指标均在范围内。

## [独立复测](repeat/cells.tsv)

| 组 | 吞吐中位数 MiB/s A → B | 变化 [配对区间] | 首行 P50 | 首行 P95 | 峰值 RSS 中位数 | 吞吐判定 |
| --- | ---: | ---: | --- | --- | --- | --- |
| AA1 | 102.601 → 102.631 | +0.030% [-0.101%, +0.174%] | +0.0136 ms (+0.26%) | +0.1618 ms (+2.85%) | +12 KiB (+0.35%) | 校准 |
| AA2 | 102.523 → 102.551 | +0.027% [-0.118%, +0.164%] | -0.0042 ms (-0.08%) | -0.0310 ms (-0.54%) | +20 KiB (+0.58%) | 校准 |
| AB1 | 102.539 → 103.029 | +0.477% [+0.378%, +0.635%] | -0.0052 ms (-0.10%), 范围内 | -0.2672 ms (-4.46%), 范围内 | -48 KiB (-1.40%), 范围内 | 未通过 |
| AB2 | 102.710 → 103.141 | +0.419% [+0.268%, +0.555%] | -0.0209 ms (-0.40%), 范围内 | -0.2330 ms (-3.86%), 范围内 | -34 KiB (-0.99%), 范围内 | 未通过 |

两组校准中，两侧的绝对差最大为 0.031 MiB/s、首行 P50 0.0136 ms、首行 P95 0.1618 ms 和峰值 RSS 中位数 20 KiB。

- AB1 的 30 种组合中，90 项在范围内，0 项无定论，0 项出现退化信号。
- AB2 的 30 种组合中，90 项在范围内，0 项无定论，0 项出现退化信号。

两组对照均通过吞吐条件的组合有 `events.2`、`skew.2`。
两轮同时通过吞吐、延迟和内存条件的组合有 `events.2`、`skew.2`。

## 不同输入和线程数下的表现

在四线程宽记录路径上，[插桩运行](method.zh-CN.md)记录的对象成员写入次数从 843,776 降至 16,384。未插桩程序的吞吐变化很小，表明减少这些写入对该用例总耗时影响有限。原始试验中两组首行 P95 变化方向相反，同版本校准的波动足以掩盖实质变化。复测两组的首行 P95 和峰值 RSS 中位数均较低。由于运行顺序、样本量、本机并行构建活动和串行实现同时变化，两次研究分别报告。

在两线程的 40,000 条事件上，原始试验的吞吐增加 10.39% 和 10.82%。首行 P95 一次超过限制，一次无法判断。复测分别增加 8.01% 和 8.30%，三项延迟与内存检查均在限制内。复测两组都通过的另一个两线程用例是偏斜输入，增幅分别为 6.69% 和 6.79%。改用四线程时，相同事件增幅为 1.95% 和 1.62%，整行输出增幅为 0.16% 和 0.18%。这些次要结果不改变主用例的结论。

## 设计与局限

[事先登记的主比较](protocol.txt)在[宽记录输入](fixtures.py)上执行 `-c --threads 4 .usage.total_tokens`。共 8,192 行，每行有一个无关的同级数组，包含 32 个对象。其余对照覆盖 [#870](https://github.com/Constantine3/rjaq/issues/870) 的 40,000 条事件、整行输出、短记录、偏斜记录和含一条超长记录的输入。线程设置包括默认、1、2、4 和 8，共 30 种组合。两个 512 KiB 上限保持不变。[分派观测](method.zh-CN.md)涵盖减少的写入、交接、格式错误、重复键、阻塞的管道、写入失败及已发布工具的比较。

每次研究先做两组独立的 A/A 校准，两侧都用基线。随后两组 A/B 比较以 A 为基线，B 为候选。固定种子的随机洗牌决定各组合的先后及每对相邻调用的顺序。计时和 RSS 分别启动进程。两个阶段都为每种组合各做一对预热。差值为正说明 B 更大。吞吐量用输入 MiB 除以总耗时中位数，耗时以秒计。首条完整输出 P95 取排序后第 `ceil(0.95 × n)` 个观测值。表中还保留 CPU 时间、退出时间、总耗时 P95 和 RSS 最大值。

- 每次研究对每个组合的每项指标分别估计噪声，取两组 A/A 绝对差值的较大者。吞吐提升须同时超过该噪声和 A 的 5%。主比较还要求配对区间下界为正。95% 区间在各组内做 5,000 次配对重采样，未计入组间和机器间的变化。
- 首条完整输出 P50 和 P95 的实质变化阈值为 0.2 ms 与 A 的 5% 中的较大者。峰值 RSS 中位数取 128 KiB 与 A 的 5% 中的较大者。增量同时超过阈值和噪声时标记退化信号。其余情况下若噪声达到阈值则无定论。“在范围内”仅表示在观测噪声下没有超过阈值的增量。
- [首次研究](original/all.json)每组每种组合含 100 对计时和 15 对 RSS。[独立复测](repeat/all.json)分别含 1,000 对和 30 对，重新随机排列并单独做 A/A 校准。计入预热，两次研究的完整组分别有 28,080 和 247,680 次调用。复测期间未并行运行其他本地构建。[复测驱动](repeat.py)还在四个 `*.host.jsonl` 文件中记录了机器负载与可用内存。所有测量均在同一台机器上完成。
- 首次 A/B 驱动在[第 2,797 次调用](interrupted/ab1.jsonl)后以状态 143 退出。[单列摘要](interrupted/paired-only.json)只计算 60 次预热之后的 1,368 个完整配对。`events.1` 第 46 轮落单的 A 侧观测仍可定位。正式测量用原种子重跑整组，没有并入先前的样本。

## 构建与对照

[构建记录](builds.json)列出完整的 CLI 和测试程序摘要及本地检查。每个可执行文件都与各自的 Rattle 裁决逐字节一致。两个候选都只在有界的工作线程切片上处理非空对象路径。存档补丁包含两项原生回归和覆盖重复祖先及损坏后缀的命令行测试。串行解码、路径识别、记录边界发现、回退及两个内存上限均保留原行为。

| 研究 | 版本 | 提交 | CLI SHA-256 前缀 | 测试程序 SHA-256 前缀 | 原生测试 |
| --- | --- | --- | --- | --- | ---: |
| original | A | `52649c33dd60` | `a75efc58121d` | `a0c80e3c3467` | 478 |
| original | B | `9a60cc6b9a23` | `ad4ef0ca7b11` | `d5ad1e6fd288` | 480 |
| repeat | A | `213d41041b0c` | `cb69de53629e` | `59b22037e422` | 481 |
| repeat | B | `16521906c857` | `523aa07b47d1` | `e6f3069d346b` | 483 |

每次比较的两侧都采用 [#865](https://github.com/Constantine3/rjaq/pull/865) 的求值器和 [#866](https://github.com/Constantine3/rjaq/pull/866) 的 192 MiB CLI 预留表空间。使用 Bazel 9.3.1 批处理模式、两个构建作业和 Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`。计时程序均未插桩或跟踪。复测两侧都采用 [#867](https://github.com/Constantine3/rjaq/pull/867) 的串行循环。在[单独的分派检查](serial/serial.zh-CN.md)中，每侧 30 种组合有 12 种直接串行开始，8 种中途转为串行，10 种完全由工作线程完成。主比较两侧均由工作线程完成。这些计数来自单独的检查，配对计时过程中没有跟踪。

## 离线复核存档

需要 Python 3.11 或更高版本、GNU coreutils、Bash 和一个包含 [#866](https://github.com/Constantine3/rjaq/commit/0d7d06eb0a364dbdf86526e3bd5e9264428acf69) 历史的可写 Git 克隆。请在此目录运行以下命令。脚本会输出解压位置。重建四份源码树会向克隆写入 Git 对象，当前工作树、索引和引用保持不变。

```bash
repo=$(git rev-parse --show-toplevel)
sha256sum --quiet -c SHA256SUMS
bash check.sh "$repo"
```

[check.sh](check.sh) 重新生成输入、核对同类工具和串行路径的表格，将每对计时程序与独立的分派记录对应，并验证随机顺序。原始日志的共有字段只存一次。[compact.py](compact.py) 必须逐字节恢复原始记录，包括每次预热。回放先重建各次校准，再重建两份完整摘要及表格。还会单独检查中断的前缀。整个复核只读已记录的测量数据，无需编译、重新测量或联网。

## 重新测量

请另用一个克隆，准备[开发环境](../../docs/development.zh-CN.md)。机器需为支持 AVX2 的 Linux x86-64，地址空间与数据段软限制均为无限，至少有九个可用物理核心。原机采用 AMD EPYC 7K83、4 KiB 页和 Python 3.13.5。[paired.py](paired.py) 中的 `TIMER` 指定 GNU time 的二进制摘要。换用不同摘要的可执行文件应单独记录实验。总时长包含启动、收集输出和进程退出。观察进程从启动时刻计算首条完整输出耗时，并读完后续输出。

将 `timer` 设为该程序的绝对路径。每次研究使用全新目录，将 `phase` 设为 `original` 或 `repeat`。重建脚本会生成本地提交号。[sources.json](revisions/sources.json) 中核对的四个源码树标识不受这些本地提交号影响。构建时可能下载固定版本的依赖。请勿启用插桩。原构建还用了仓库和磁盘缓存，并要求本地保留生成的证明与测试产物。

```bash
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
scratch=$(mktemp -d)
python3 -IBS revisions/recreate.py "$repo" --local-ids > "$scratch/trees"
case "$phase" in
  original) driver=paired.py; flags=() ;;
  repeat) driver=repeat.py; flags=(--repeat) ;;
  *) exit 1 ;;
esac
for side in before after; do
    name="$phase-$side"
    id=$(awk -v name="$name" '$1 == name {print $3}' "$scratch/trees")
    git -C "$repo" worktree add --detach "$scratch/$side" "$id"
    (
        cd "$scratch/$side"
        printf '%s\n' 'startup --batch' 'build --jobs=2' > user.bazelrc
        RJAQ_PREBUILT=1 ./scripts/setup.sh
        bazel test //:rjaq_test --nocache_test_results --test_output=errors
        ./scripts/test.sh --check-native
        for file in rjaq rjaq_test_harness; do
            cmp "bazel-bin/$file" "bazel-bin/$file.verdict"
            sha256sum "bazel-bin/$file"
        done
    )
done
```

两侧构建完成后，测量期间避免其他本地构建。将 `cpus` 设为八个不同物理核心上的 CPU 编号，以逗号分隔。给 `observer` 另分配一个物理核心。原设置为 `26,28,30,32,34,36,38,40` 和 `44`。两侧均继承相同的八个 CPU，包括默认线程和单线程对照。驱动在各组开始前和结束后核对可执行文件摘要，并在每组比较前检查两份校准记录。

```bash
out="$scratch/results"
args=(--repo "$scratch/before" --time "$timer" --cpus "$cpus" --observer "$observer")
args+=(--base "$(git -C "$scratch/before" rev-parse HEAD)" --before "$scratch/before/bazel-bin")
args+=(--tip "$(git -C "$scratch/after" rev-parse HEAD)" --after "$scratch/after/bazel-bin")
for block in aa1 aa2; do
    python3 -BS "$driver" "$block" "$out" "${args[@]}"
done
python3 -BS analyze.py noise "$out" "${flags[@]}"
for block in ab1 ab2; do
    python3 -BS "$driver" "$block" "$out" "${args[@]}"
done
python3 -BS analyze.py all "$out" "${flags[@]}"
python3 -IBS table.py "$out/all.json" > "$out/cells.tsv"
```

独立查看生成的表格，标明版本和机器设置的变化，保留中断记录。测量阈值不用于 CI。
