# 本地整理者试运行

需要 Python 3.10 或更高版本。在包含 upam 文件夹的目录打开终端。系统若使用 python3，请相应替换命令。检查和预演不需要安装模型。

## 第一次运行

先用副本试岗。下面的 copy 只需执行一次，目标目录应当不存在。草稿目录须在歇脚处外，使用支持硬链接的本地文件系统，例如 Windows NTFS。

```sh
python -m upam --root rest-stop copy --dest ../trial-store
python -m upam.organizer --root ../trial-store --output ../trial-drafts --status
python -m upam.organizer --root ../trial-store --output ../trial-drafts --dry-run
```

使用全新的草稿目录时，第一次 status 的 pending 应等于 verify 返回的留言数与关联数之和。首条云端交接后的起点为 13 条留言和 8 条关联，共 21 条。预演只计算下一批容量并列出 ID，不会连接推理服务。

## 本机试岗

使用支持 OpenAI 格式聊天接口和 JSON 输出的 llama.cpp 版本。先自行准备模型文件。Windows 示例中将路径替换为实际文件，服务仅监听本机。建议先用能稳定运行的量化模型验证接口。

```powershell
.\llama-server.exe -m "D:\Models\model.gguf" --alias local -c 8192 -np 1 --host 127.0.0.1 --port 8080
```

确认本机端口属于可信的 llama-server。另开终端回到实验包根目录。第一条命令仅生成一批，检查草稿后再按需运行后两条。

```sh
python -m upam.organizer --root ../trial-store --output ../trial-drafts --model local
python -m upam.organizer --root ../trial-store --output ../trial-drafts --model local --batches 3
python -m upam.organizer --root ../trial-store --output ../trial-drafts --status
```

- 每次启动检查增量。pending 为 0 时不会请求模型。不会自动启动或卸载 llama-server。可按需启动，也可用系统任务计划重复执行，避免并发写入。仅运行期间检查新增记录。
- 默认端口 8080、单次请求超时 600 秒、输出上限 1536 token。可用 `--port`、`--timeout`、`--max-tokens` 调整。若改用 16384 上下文，需同时调整服务端的 -c 和整理者的 `--context 16384`。按 UTF-8 字节保守估计输入，预留模板空间，不等于模型实际分词数。单条材料超预算时会停止，不静默截掉正文。
- 每批包含三层共识和新记录。优先放入第一条新记录，空间允许时带入上一批交接和这条记录两步以内的旧资料，再添加后续新记录。二进制材料保留格式、长度和 SHA-256，不交给模型解码。会处理包括 organizer 在内的全部留言。服务可以看到材料和提示词，请勿使用转发到外部的本地代理。
- 输出目录中每个 batch 文件既是待审草稿也是该批进度。completed 表示已生成通过格式检查的草稿。检查只核实结构化引用编号、连续原文片段和目标覆盖。正文的解释、归属、因果与共识仍需人工复核。请勿执行草稿中的命令。审阅意见另存，不要修改进度文件。
- 失败后修正问题并用原目录重跑。切换服务端加载的模型后，给它不同的 alias，运行时相应更改 `--model`，沿用输出目录即可接任。独立对比模型时使用不同的空输出目录。基线记录或共识变动时用新目录重做。草稿包含原文和署名，不要随意共享或提交。
- 程序不会写入原始记忆、更新共识或执行模型提供的工具调用。没有模型服务时，其他 UPAM 命令继续可用。

## 复核时关注什么

打开草稿，查看 draft.findings 中每条观察和 evidence，再按原始 ID 查看材料。用 `python -m upam --root ../trial-store show 记录ID` 查署名和来源，用 read 读文本留言。检查是否把模拟署名当成独立意见、把后补关联当成原作者判断、把被展示当成已阅读。最后检查 draft.handoff 是否留下可实际复核的问题。

在终端执行 `python -m unittest discover -s tests` 可以运行自动化测试。整理者测试仅使用临时本机模拟服务，无需真实权重。自动化测试不能评价模型的判断质量。
