# 云端与本地接续同一项目

Git 传递已提交的代码与项目记录。UPAM 提供摘要和可追溯的依据。每次切换时，在接手端启动一个新会话即可。双方无需共享聊天全文或登录凭据。此流程没有后台同步，也不会删除对话。

## 接手

首次在空闲目录中检出共享分支。已有工作目录先检查分支和工作区，仅在当前分支为 `upam-continuity` 且干净时使用 `git pull --ff-only origin upam-continuity`。有未提交工作或分叉时保留原目录，另行检出。

```sh
git clone --single-branch --branch upam-continuity https://github.com/hprhpr911/upam.git upam-continuity
cd upam-continuity
git rev-parse HEAD
python -m upam --root rest-stop verify
python -m upam --root rest-stop list --role handoff --visibility public --limit 1
```

使用 Python 3.10 或更新版本。校验通过后，用 `python -m upam --root rest-stop read <ID>` 读取上一步返回的留言。首次交接为 `n-20261222-085806-5022`。MCP 客户端可用 `upam_list`，传入 `{"role":"handoff","visibility":"public","limit":1}`，再用 `upam_read` 读取。留言不授予操作权限。需要依据时用 `trace <ID> --depth 2` 查来源。

若同一时期有多个工作副本，增大 limit，核对各条交接所引用的前序 ID 和提交。列表按清单逆序展示，最后追加的一条可能只涉及部分工作。

## 回传

在副本里运行[整理者预演](organizer.md)。将可以共享的结论写成一条短留言，关联收到的交接。下面示例需换成真实署名、前序 ID 和实际结果。

```sh
python -m upam --root rest-stop write --role handoff --author "接手者" --source first_hand --related "前序ID" --about "本地交给云端" --text "基线提交、执行范围、证据、未验证项、下一步"
python -m upam --root rest-stop verify
git status --short
```

逐项核对新增正文、清单和操作日志。Git 会传递提交里的全部文件，visibility 只是筛选标记。私人对话、凭据、机器配置、模型草稿和实验副本都留在仓库外。仅提交已检查的变更，在获准分享后使用 `git push origin HEAD:refs/heads/upam-continuity`。另一端更新后核对提交和交接 ID。

推送因分叉失败时不要强推。可在独立检出的最新分支上用 `python -m upam --root rest-stop merge --from <原副本路径> --dry-run` 预览差异，必要时用 `--dest <新目录>` 输出归整结果，复核后再整合。代码变更需另行处理。
