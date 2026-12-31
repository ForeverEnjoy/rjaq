# 四组普通文件上的 .n 对照结果

[English](comparison.md) | 简体中文

2026-12-31。34 个正式版程序共 136 个组合。100 个通过资格检查，100 个通过预热及五轮测量。

每格为五次墙钟时间中位数（毫秒）和五次峰值 RSS 的中位数（MiB）。每条命令固定在同一逻辑 CPU，包含启动和输出。输入均为合法 JSONL，这些命令行数据无法单独衡量分块定位、值构造或错误处理。不同调用组分开报告。

表中链接指向上游文档。发行来源和精确版本见 [程序清单](programs.json)。

## 相同参数 `-c .n FILE`

| 工具 | 短记录 | 丢弃大字段 | 跳过嵌套 | 选中大字段 | 依据与范围 |
| --- | ---: | ---: | ---: | ---: | --- |
| [rjaq](https://raw.githubusercontent.com/Constantine3/rjaq/6b93175074145b2d890e7037ca9c07d5dcbbdc05/README.md) | 272.898 / 2.55 | 4.589 / 2.55 | 40.024 / 2.55 | 8.931 / 3.29 | 正式版二进制与配方摘要一致，四份文件都作为命令行对照。 |
| [jq](https://raw.githubusercontent.com/jqlang/jq/34f7186b86743a083a589741b6cea95293524108/README.md) | 226.072 / 2.68 | 36.598 / 2.67 | 91.487 / 2.68 | 108.102 / 2.69 | 每个输入输出一个标量，保留顺序并核对两个输出流。 |
| [jaq](https://raw.githubusercontent.com/01mf02/jaq/aba8cad2067e7e854a6fc4f1879bb728150e1a0a/README.md) | 336.947 / 10.44 | 7.222 / 15.91 | 55.427 / 13.97 | 13.410 / 15.92 | 使用固定加载器执行正式版及相同过滤器，保留整数和字符串两类输入。 |
| [gojq](https://raw.githubusercontent.com/itchyny/gojq/d12562d5df5ce08fad7b6389861dd3fd9d50d5db/README.md) | 834.490 / 11.20 | 16.411 / 9.73 | 246.712 / 11.24 | 26.891 / 10.39 | 按相同参数运行独立求值器，同时核对大字段被保留和被丢弃的情形。 |
| [qj](https://raw.githubusercontent.com/6/qj/67569d66af8cb337b6c33e65060cd0a55385eac2/README.md) | 71.642 / 9.03 | 5.736 / 12.65 | 10.448 / 12.03 | 8.089 / 12.68 | 复核加载库和所有标量输出，保留相同文件接口。 |
| [sjq](https://raw.githubusercontent.com/simdjson/sjq/107f89c40a0b0439dc61b02fdbe211bd62bdc204/README.md) | 24.206 / 13.75 | 3.912 / 5.22 | 9.223 / 11.42 | 6.928 / 7.55 | 核对 SIMD 提取值及顺序。合法输入测量与错误尾部语义分开。 |
| [zq](https://raw.githubusercontent.com/Enriquefft/zq/979276c6618148ecebce071527d2daf63f1af2f3/README.md) | 105.712 / 2.96 | 4.155 / 2.17 | 25.416 / 2.15 | 21.894 / 3.56 | 四份材料均按字节核对，结论仅限本次查询。 |

## 传入文件名的原生命令

| 工具 | 短记录 | 丢弃大字段 | 跳过嵌套 | 选中大字段 | 依据与范围 |
| --- | ---: | ---: | ---: | ---: | --- |
| [qq](https://raw.githubusercontent.com/JFryy/qq/76cb81f8ab5f38f5dd956082369a5abe416d53d5/README.md) | 787.135 / 262.45 | 退出码 1 | 282.144 / 106.53 | 退出码 1 | 对 JSONL 数组逐项取值。含 128 KiB 字段的两份输入均因扫描器长度限制被拒绝。 |
| [tq](https://raw.githubusercontent.com/commandzero/tq/214b39945989edcfc3b693b21c27bf6c5fd1f366/README.md) | 超时 | 267.941 / 19.86 | 8479.961 / 13.27 | 273.315 / 19.93 | 按 JSONL 解码。短记录用例超时，保留其余三份精确匹配的输出。 |
| [fq](https://raw.githubusercontent.com/wader/fq/6f01e5ba28957801ba6154458c0e89d1eb7e8941/README.md) | 31150.377 / 244.65 | 102.651 / 43.02 | 556.164 / 154.49 | 106.477 / 46.32 | 使用内置 JSONL 解码器后逐项取值，解决先导试验的短记录超时。 |
| [yq](https://raw.githubusercontent.com/mikefarah/yq/c445872bc57a912fb752f753abb620fd249f8f09/README.md) | 2853.450 / 24.80 | 26.138 / 16.93 | 600.969 / 17.44 | 29.013 / 18.49 | 指定 JSON 读取和紧凑 JSON 输出，核对记录分隔符。 |
| [fx](https://raw.githubusercontent.com/antonmedv/fx/0cd57fae925d65f2f488b227d9c141316859e893/README.md) | 2741.452 / 30.93 | 40.266 / 29.41 | 340.918 / 30.40 | 175.043 / 30.57 | 以严格 JavaScript 表达式序列化结果，保留字符串引号。 |
| [jello](https://raw.githubusercontent.com/kellyjonbrazil/jello/8af3970366723eb40408ad823edbf2b893e9617e/README.md) | 1615.077 / 22.30 | 62.983 / 23.06 | 214.815 / 22.46 | 89.290 / 23.12 | 用 Python 生成器逐条提取字段，两种标量都核验最后一个换行。 |
| [mlr](https://raw.githubusercontent.com/johnkerl/miller/be73dcd88b96976f06c21e2a2cd9c0f74b653bd5/README.md) | 720.743 / 115.37 | 59.799 / 33.19 | 667.909 / 198.91 | 65.236 / 45.89 | 读取 JSONL 并打印 JSON 编码后的字段，保留字符串双引号。 |
| [polars](https://raw.githubusercontent.com/pola-rs/polars/08b2814ce6386c0efe0fea512912353f42a8b7b6/README.md) | 294.382 / 64.06 | 215.059 / 63.86 | 235.085 / 62.85 | 209.389 / 74.76 | 提取单列并去表头。CSV 引号规则在本组整数和英文字母上匹配，其他字符串的转义规则可能不同。 |
| [duckdb](https://raw.githubusercontent.com/duckdb/duckdb/8d78114e90a53823803660bf821f6073ac87da8c/README.md) | 104.771 / 57.17 | 78.752 / 52.11 | 101.908 / 71.75 | 83.649 / 61.35 | 限定单线程 SQL，以 to_json 输出所选列并核对顺序。 |
| [qsv](https://raw.githubusercontent.com/dathere/qsv/00998d00c5793f3cc394c6d06f2ee77624e457a1/README.md) | 字节不符 | 字节不符 | 字节不符 | 字节不符 | SQL 投影包含 CSV 表头，保留原始结果，四份均不计时。 |
| [dsq](https://raw.githubusercontent.com/multiprocessio/dsq/0ff1a1218f57fbd81d9dae48e82cbe3f24572b88/README.md) | 字节不符 | 字节不符 | 字节不符 | 字节不符 | SQL 查询返回对象数组，排除带额外封装的结果。 |
| [trdsql](https://raw.githubusercontent.com/noborus/trdsql/d02cd91adc553408935605f09217b5ade48f766d/README.md) | 429.581 / 18.97 | 43.173 / 22.20 | 201.828 / 24.17 | 字节不符 | SQL 原始输出保留整数，但去掉字符串引号，仅计时整数用例。 |
| [logq](https://raw.githubusercontent.com/MnO2/logq/c11d15aca9a2c0be70d1106453fc8ded44cc72b1/README.md) | 23.878 / 5.96 | 5.116 / 5.96 | 9.813 / 5.70 | 字节不符 | 限定一个扫描线程。CSV 输出缺少 JSON 字符串引号，保留整数用例。 |
| [jsift](https://raw.githubusercontent.com/aikoschurmann/jsift/e931e21c138b8f6a3597f0dea8c41530d797be09/README.md) | 35.561 / 4.52 | 9.365 / 5.07 | 12.898 / 5.07 | 字节不符 | TSV 提取目标列，字符串未加引号，排除选中大字段的用例。 |
| [super](https://raw.githubusercontent.com/superdb/super/b57661b49662d9ccc352f0d2940d082e905451ed/README.md) | 152.525 / 44.16 | 32.791 / 49.15 | 40.349 / 53.93 | 59.349 / 63.27 | 逐项输出选中的 JSON 值并核对完整顺序。 |
| [jg](https://raw.githubusercontent.com/micahkepe/jsongrep/28d55ce89546178b281951aac2cb249762cafc92/README.md) | 130.888 / 1.83 | 7.182 / 1.95 | 70.352 / 1.88 | 12.624 / 2.09 | 使用机器可读的 JSONL 路径提取方式，核对无标签和色彩字节。 |
| [jdx](https://raw.githubusercontent.com/eladbash/jdx/ebe4c3c880c578069e15245acac5920288fbd5dc/README.md) | 字节不符 | 字节不符 | 字节不符 | 字节不符 | 非交互 NDJSON 查询输出输入对象且缺少最后一个换行，四份均排除。 |
| [jql](https://raw.githubusercontent.com/yamafaktory/jql/3caa45eda5284864d4639317ccea3273874f03c2/README.md) | 128.479 / 57.20 | 6.401 / 18.00 | 18.006 / 31.23 | 16.655 / 41.23 | 用逐行读取器和内联 JSON 选择器，范围限于每行一个值。 |
| [jp](https://raw.githubusercontent.com/jmespath/jp/1331b6f3cbdbea8820b89eea5b8d1a92148f6b32/README.md) | 字节不符 | 字节不符 | 字节不符 | 字节不符 | 直接对文件投影时每份材料只输出一个 null，排除该单文档路径。 |
| [jj](https://raw.githubusercontent.com/tidwall/jj/edc12d8082f6012a0b3577f3421f18eb42b51a12/README.md) | 字节不符 | 字节不符 | 字节不符 | 字节不符 | 流选择器输出一个数组，保留分帧差异，四份均排除。 |
| [nu](https://raw.githubusercontent.com/nushell/nushell/9d9b5bd62f818f160df11c0e6cea6482fb7459d0/README.md) | 1640.256 / 30.36 | 20.097 / 30.04 | 78.093 / 30.16 | 30.808 / 30.36 | 严格逐行读取 JSON 对象，逐条打印序列化结果。仅拼接会缺少最后的换行。 |
| [jonq](https://github.com/duriantaco/jonq/blob/78f3ff06c48b456d573f589558d34771fd9137f0/README.md#L134-L156) | 退出码 1 | 334.703 / 53.17 | 712.473 / 100.24 | 退出码 1 | 使用原始标量投影。保留两份匹配结果，并记录另外两份分块限制错误。 |
| [flatjsonl](https://github.com/vearutop/flatjsonl/blob/af23716c5a658284a90333fb240582717eaacb01/README.md#L333-L336) | 标准错误流非空 | 标准错误流非空 | 标准错误流非空 | 字节不符 | 原始字段读取器在详细级别零仍输出进度，还缺少字符串引号。要求标准错误流为空。 |

## 标准输入重定向到普通文件的原生命令

| 工具 | 短记录 | 丢弃大字段 | 跳过嵌套 | 选中大字段 | 依据与范围 |
| --- | ---: | ---: | ---: | ---: | --- |
| [sq](https://raw.githubusercontent.com/neilotoole/sq/33b617f03b86a56ca62fa4171702ea2ac2a13cc0/README.md) | 3218.159 / 132.68 | 778.988 / 108.28 | 1148.704 / 100.25 | 926.078 / 112.89 | 对单列文本使用 json_quote，修正先导 CSV 输出缺失字符串引号的问题。 |
| [dasel](https://raw.githubusercontent.com/TomWright/dasel/10a84d04b959afe5121bdbc172b3e50369370ac7/README.md) | 字节不符 | 字节不符 | 字节不符 | 字节不符 | 紧凑 JSON 输出仍含额外空行，排除四份不匹配的结果。 |
| [ndjson-map](https://github.com/mbostock/ndjson-cli/blob/dcff1be298070fc4df88776442ca200768a4b970/README.md) | 766.683 / 68.34 | 99.676 / 53.14 | 168.079 / 50.95 | 109.289 / 57.49 | 在标准输入重定向到普通文件时使用 d.n，作为新增的流式处理对照。 |
| [jsonfilter](https://github.com/jsonlines/jsonfilter/blob/7180dfb6695cb4df7677a807c2fd79724154ce70/readme.md) | 591.754 / 50.99 | 214.854 / 82.73 | 216.100 / 50.45 | 290.018 / 83.55 | 按键名提取，核对每个标量及最后的换行，作为新增的流式解析对照。 |

## 所有输入均排除的工具

- [jqp](https://github.com/noahgorstein/jqp/blob/79214e6ec436ded2eef3eb6cccc36cc0ad54ae0e/README.md#L48-L66) · [release](https://github.com/noahgorstein/jqp/releases/tag/v0.9.0) · 交互式 jq 编辑器。
- [jless](https://github.com/PaulJuliusMartinez/jless/blob/21dd6100edb47145bb9570931bec29697bcd0d9b/README.md#L3-L22) · [release](https://github.com/PaulJuliusMartinez/jless/releases/tag/v0.9.0) · 交互式文档浏览器。
- [gron](https://github.com/tomnomnom/gron/blob/badf401da553eb41b7ffde4be6a64809ed0ed846/main.go#L53-L67) · [release](https://github.com/tomnomnom/gron/releases/tag/v0.7.1) · 输出路径赋值，还需额外的选择和重建。
- [jsonl-cli](https://github.com/Raknaos/jsonl-cli) · [release](https://github.com/Raknaos/jsonl-cli/releases) · 没有 GitHub 正式发行包。仅源码实现未纳入正式版对照。

## 先导试验与命令调整

先导试验共 136 项，92 项精确匹配。正式筛查重新执行全部组合。fq 从逐行调用 fromjson 改为内置 JSONL 解码器，解决短记录超时。Nushell 改用逐行打印，保留最后的换行。sq 改为单列文本和 json_quote，保留字符串引号。jonq 原来输出对象，改用原始投影后，丢弃大字段与跳过嵌套两组通过。短记录和选中大字段仍然触发分块限制。
