# 复现范围定位的测量结果

[English](REPLAY.md) | 简体中文

## 离线核验已保存的测量记录

在 Linux 上准备好 Bash、GNU coreutils 和 Python 3.11 或更高版本，然后在本目录运行以下命令。

```bash
bash verify.sh
```

脚本会核验两份清单，重新生成输入，检查偏移量和计数器读数，重新计算所有计时中位数，并核对命令行对照结果和同类工具的对比表。整个过程无需联网，也无需第三方二进制程序。随附文件可用于检查数据的一致性。仅凭这些文件，无法确认远端可执行文件的真实性，也无法重新运行证明检查。

公开数据中的驱动程序诊断信息只保留了输入文件名，省去了绝对路径中的目录部分。实际测试时，已在这次替换前完整比对标准输出和标准错误。两份裁决日志和校准记录用 `$EXECROOT`、`$RATTLE_ROOT` 和 `$ADAPTER` 代替本地路径前缀。原始驱动说明保存在 [run-readme.txt](adapter/run-readme.txt)，可复查源码摘要。[patches.json](adapter/patches.json) 以文件名为键，按 UTF-8 原样保存了三份统一差异格式的补丁。构建驱动程序时会从源码重新生成前两份，校准时会重新生成第三份。运行以下命令即可直接提取补丁副本，无需构建。

```bash
python3 -IBS - <<'PY'
import json, pathlib, tempfile
out = pathlib.Path(tempfile.mkdtemp())
for name, text in json.loads(pathlib.Path("adapter/patches.json").read_text()).items():
    assert name in ("plain.patch", "count.patch", "all-control.patch")
    (out / name).write_bytes(text.encode())
print(out)
PY
```

## 重新构建和测量

在 Linux x86-64 上检出 [build.json](build.json) 指定的提交，确保工作树干净，并按项目固定的版本配置环境。按照[贡献指南](../../CONTRIBUTING.zh-CN.md)构建 CLI 和测试运行器，并用 Rattle 检查证明。本次主线测量使用通过证明检查的二进制程序。验证覆盖全部 453 项原生测试、独立命令行测试、规模检查、差分测试和计划器测试，还检查了从指定版本升级和同一构建自升级的行为，并与固定版本的上游程序和稳定版进行了对比。[programs.json](peers/programs.json) 记录了稳定版发布产物和配方的标识信息。

请在临时副本中操作，保留原始归档记录。以下示例从存放测量记录的目录开始。请填入仓库工作树、已核验的发行版可执行文件和 GNU time 的绝对路径，并选择主机允许使用的一个逻辑 CPU。

```bash
set -euo pipefail
repo=/absolute/path/to/rjaq
released_cli=/absolute/path/to/rjaq-linux-x86_64
timer=/absolute/path/to/gnu-time
cpu=46
test "$(git -C "$repo" rev-parse HEAD)" = 7b2ac61a3d27cb91eefd5c8cdd584465ee3c23a0
cmp "$repo/bazel-bin/rjaq" "$repo/bazel-bin/rjaq.verdict"
cmp "$repo/bazel-bin/rjaq_test_harness" "$repo/bazel-bin/rjaq_test_harness.verdict"
sha256sum "$released_cli" "$repo/bazel-bin/rjaq" "$timer"
scratch=$(mktemp -d)
cp -R . "$scratch/evidence"
cd "$scratch/evidence"
python3 -IBS generate.py data
fixtures="$PWD/data"
execroot=$(cd "$repo" && bazel info execution_root)
base="$execroot/bazel-out/k8-fastbuild/bin/external/rattle+"
export RATTLE_BIN="$base/rattle"
export RATTLE_LIBRARY="$base/library"
(
  cd adapter
  bash build.sh "$repo"
  python3 calibrate.py "$fixtures"
  python3 verdict.py "$execroot" plain count --threads 4
  python3 check.py "$fixtures" --reference "$released_cli" --verdict --json checks-release-new.json
  python3 check.py "$fixtures" --reference "$repo/bazel-bin/rjaq" --verdict --json checks-main-new.json
)
taskset -c "$cpu" python3 -IBS controls.py --stable "$released_cli" \
  --current "$repo/bazel-bin/rjaq" --out controls-new.json
taskset -c "$cpu" python3 -IBS compare.py --stable "$released_cli" \
  --current "$repo/bazel-bin/rjaq" --timer "$timer" --out timing-new.json
```

请对照 [timing.json](timing.json) 和[适配器标识记录](adapter/identities.json)核验摘要。驱动程序将计时器参数解析为一个可执行文件的路径，传给共用的[测量代码](peers/meter.py)，并在计时前后核验同一个文件。程序用单调时钟测量从启动进程到进程结束的耗时，用 GNU time 记录峰值 RSS 和块读写计数。超时时间为 120 秒。监控程序每隔 50 ms 读取一次直接启动的工具进程的 RSS，与 4 GiB 阈值比较，并在进程结束后核对峰值。轮询只能检测是否超出阈值，无法强制限制内存用量。

所有轮次共用一个以 711 为种子的随机数生成器，每轮都打乱 20 种组合的执行顺序。第 0 轮用于预热。全部 120 次调用都分别保留了耗时、RSS、块读写计数、退出状态和两个输出流的摘要。其中 72 次适配器调用还即时核对了已处理的字节数和记录数。每种输入与驱动程序的组合都在 `stats` 字段中保留最后一条匹配记录，共 12 组。计数和轨迹采集分开运行。记录的取舍与数据大小和实测耗时无关。

[适配器说明](adapter/README.zh-CN.md)介绍了三种模式、计数口径和仅用于测试的正向对照。[同类工具调研](peers/README.zh-CN.md)另列了执行顺序、排除项、命令、发行版核验步骤和原始样本校验程序。

新主线使用 3 次完整实验，保留全部 360 次调用。示例命令重跑其中 1 次。请为另外两次分别指定不同的输出路径，汇总时使用 [aggregate.py](aggregate.py) 对应的 3 个文件名。只排除每份文件中的预热样本。
