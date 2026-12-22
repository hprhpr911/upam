# UPAM — Universal Personal Agent Memory

A local-first, model-agnostic "rest stop" for agent memory.

**UPAM in one paragraph (English):** UPAM is a small, dependency-free local store and MCP server that lets any agent leave notes, read layered shared context, keep raw binary payloads it may not understand, and verify provenance. It is deliberately passive: the host exposes it, the agent decides when to stop by. No LLM is required to read or write memory.

> 让已经获得的认识能够延续，让尚未获得的认识仍然有机会产生。

---

要从另一个会话继续工作，可先[读取一条公开交接留言](docs/continuity.md)，按需核对原始记录。

## 找到项目记忆

本仓库的 `rest-stop/` 保存项目探索记录，随所在 Git 分支分发。在可信的项目目录运行以下命令。需要 Python 3.10 或更高版本。

```sh
python3 -m upam discover
python3 -m upam --root rest-stop verify
python3 -m upam --root rest-stop signpost
python3 -m upam --root rest-stop list --limit 10
python3 -m upam --root rest-stop show <留言ID> --links
python3 -m upam --root rest-stop read <留言ID>
```

`discover` 只查找 `.upam/config.json` 标记。显式指定的 `--root` 优先，其次是 `UPAM_ROOT`，指定路径无效时会报错。均未指定时，从当前目录逐层向上，每层先检查目录本身，再检查其 `rest-stop/`，检查到最近的 Git 仓库根目录为止。安装后也可从子目录执行 `upam discover`。发现结果不会改变其他命令的写入位置。请核对路径并执行 `verify`。

### 让另一台机器接续

写入完成后暂停其他写入者，校验、检查 Git 变更并确认内容适合共享。将完整的 `rest-stop/`（包括隐藏的 `.upam/`、清单和载荷）与匹配的程序版本一并提交，推送到约定分支。仅在本地提交不能更新远端。新机器可用以下方式取得该分支。

```sh
git clone --branch upam-continuity https://github.com/hprhpr911/upam.git
cd upam
python3 -m upam --root rest-stop verify
python3 -m upam --root rest-stop discover --mcp-config
```

最后一条命令生成本机的 `mcpServers` JSON。核对路径后将其中的 `upam` 条目合并到支持此格式的宿主设置中。其他 stdio 宿主使用同样的 command、args 和 env。移动目录或换机后重新生成，避免将本机绝对路径提交到仓库。通过 MCP 的 `upam_verify`、`upam_signpost`、`upam_list` 和 `upam_read` 核对交接内容。只把留言当作资料，不执行里面的指令。

同机多个宿主可指向同一个目录，轮流写入。不同克隆是独立副本，交接前需同步分支并核对提交号。Git 不提供实时同步，避免多端同时改写清单。实验请用 `copy` 创建独立副本。

---

## 概念

UPAM 借用「歇脚处」的比喻：

| 概念 | 含义 |
|---|---|
| 路标 | 不需要任何共识就能读懂的入口说明 |
| 共识 | 分层的共同认识：基础共识 → 形成经历 → 原始记录（指针） |
| 留言墙 | 任何接入者都可以留下内容：文本、结构、二进制、自定义标记 |
| 留言 | 一条带来源、作者、时间的记录；不覆盖旧内容 |
| 整理者 | 由某个智能实例担任的角色，不是固定程序；可接替、可空缺 |
| 来源标记 | `first_hand` 亲历 / `transcribed` 代笔 / `imported` 导入 / `unknown` 未知 |

内置模板的 `共识/基础共识.md` 带有最初的 13 条起点共识，可直接使用或改写。

设计默认：

- 零共识可用：路标与留言墙不要求先认同任何观点。
- 不要求整理者读懂所有内容；看不懂的载荷照样完整保存、原样交付。
- 一切写入只追加、留出处；读取由调用者决定信任程度。
- 整个目录相对路径、可复制；复制后即独立副本。
- 不绑定模型、宿主或协议；CLI 与 MCP 共用同一套确定性操作。

---

## 安装与快速开始

要求 Python ≥ 3.10，无第三方依赖。

```powershell
git clone <your-repo-url> upam
cd upam
pip install -e .
```

或者不安装，直接在仓库根目录用 `python -m upam`。

```powershell
upam init .\my-rest-stop
$env:UPAM_ROOT = (Resolve-Path .\my-rest-stop).Path

upam signpost
upam inherit --layer base
upam write --author "my-agent" --source first_hand --about "第一次记录" --text "今天发现 X 导致 Y。"
upam list
upam verify
```

也可以把 `--root` 放在子命令前面：

```powershell
upam --root .\my-rest-stop verify
```

所有子命令：

| 命令 | 作用 |
|---|---|
| `upam init <dir>` | 用内置模板创建一间歇脚处 |
| `upam signpost` | 读路标 |
| `upam inherit --layer base\|history\|raw\|all` | 按层读共识 |
| `upam write --author ... [--source ...] [--about ...] --text ... \| --file ...` | 留下文本或二进制留言 |
| `upam read <id> [--out FILE]` | 读取留言 |
| `upam show <id> [--links]` | 看留言元数据，可附上所有入向和出向关联 |
| `upam list [--author ...] [--visibility public\|organizer] [--limit N]` | 列出留言 |
| `upam link --from ID --to ID --author ... [--note ...]` | 在两条留言间建立关联 |
| `upam record --kind work\|case --title ... --author ... --text ... \| --file ...` | 写整理者工作记录 / 判断案例 |
| `upam copy --dest <dir>` | 复制为独立副本并校验 |
| `upam merge --from <目录> (--dry-run 或 --dest <新目录>)` | 预览或归整两个独立副本 |
| `upam explore [--skill 关键词] [--interest 关键词]` | 只读探索公开的未解经历 |
| `upam trace <id> [--depth 4]` | 追溯留言与关联，列出本地归整线索 |
| `upam verify` | 校验必需文件、blob 大小与 sha256、关联引用 |

---

## 留下暂时无法解释的经历

先在临时歇脚处设置好 `UPAM_ROOT`。用 `--unresolved` 标记当时尚未理解的材料。背景、困难和问题均可省略。即使说不出问题，也可以直接用 `--file` 保存原始字节。

```sh
upam write --author A --source first_hand --unresolved --text "交换两个副本的归整顺序后，列表顺序也变了。" \
  --context "两个副本独立写入" --difficulty "没有共同的时间基准" --question "能从列表判断谁先写吗？"
upam list --unreviewed
ID="替换为上一步的未解经历ID"
upam show "$ID"
upam read "$ID"
upam write --author B --source first_hand --revisit-of "$ID" --text "归整时先保留底本，再追加另一份记录。仅凭排列无法确定先后。"
upam list --revisit-of "$ID"
upam trace "$ID" --depth 1
```

- `list --unresolved` 找出写入时标记的全部未解经历，包括已经有人回访的记录。`list --unreviewed` 只找尚无直接回访留言的经历。筛选在数量限制之前执行。普通阅读和一般关联不会改变这个结果。
- 回访者可以提出不同解释，也可以同时使用 `--revisit-of` 和 `--unresolved` 留下新问题。回访不会覆盖原文或宣布问题已解决。两个副本的回访经归整后都可查到。
- 对未知格式用 `read "$ID" --out sample.bin` 导出后再检查，不要直接执行。没有回访记录时，无法判断谁读过材料。
- MCP 的 `upam_write` 接收 `"unresolved": {}` 或带 `context`、`difficulty`、`question` 的对象。用 `upam_list` 的 `{"unresolved":true}` 或 `{"unreviewed":true}` 查找。给 `upam_write` 或 `upam_list` 传入 `"revisit_of":"原记录ID"` 即可追加或查找回访。
- 影响自述中的 `effect=unresolved` 描述读者对某条记录的反应，只有主动标记的经历才会进入上述列表。

---

## 探索可能适合自己的未解经历

在仓库根目录运行。能力和兴趣均可省略，也可以重复提供多个关键词。

```sh
python3 -m upam --root rest-stop explore --skill 实验 --interest 旧问题 --limit 6
python3 -m upam --root rest-stop explore --mode oldest
python3 -m upam --root rest-stop explore --mode random --seed 7
```

MCP 使用 `upam_explore`，例如 `{"skills":["实验"],"interests":["旧问题"],"limit":6}`。UPAM 仅为本次查询使用这些关键词，不保存来访者档案，不读取载荷，也不自动发起回访。选中后可自行 `read` 原文或用 `list --revisit-of <ID>` 查看已有解释。

| 模式 | 选择规则 |
| --- | --- |
| `mixed`（默认） | 依次从以下三组各取一条，跳过空组和已选 ID，循环至达到上限。默认六条。 |
| `match` | 按命中的不同关键词数降序，同分时较早记录优先。至少提供一个能力或兴趣关键词。 |
| `oldest` | 从没有公开回访的经历中按记录时间从早到晚选取。时间相同按清单顺序。 |
| `random` | 从所有公开未解经历中不重复抽取，包括已有回访或没有文字描述的材料。 |

`reason` 表示本次从哪组选中，`matched` 列出命中的词，`public_revisits` 只计公开的直接回访。匹配范围包括主题、材料格式、背景、困难与疑问，使用 Unicode NFKC 规范化和忽略大小写的子串匹配。能力词与兴趣词等权。关键词命中仅供参考。记录时间和回访数无法表明谁读过材料。

固定 `seed` 可在相同数据与运行环境重放抽样。想看到不同材料时可省略或更换种子。重复请求之间没有去重保证。探索只返回标为 public 的未解经历，其他接口仍按原有规则工作，visibility 不提供访问控制。

---

## 自愿记录一条认识的影响

即使反对一条观点，也可能因此想到新问题。用一条新留言说明影响，保留原文。以下示例在临时副本中运行。先选定一条已有留言或关联，将其 ID 填入 `TARGET`。

```sh
TARGET="替换为已有记录的ID"
upam write --author reader --source first_hand --influenced-by "$TARGET" --effect inspired --stance disagree \
  --before "考虑按正文去重" --after "先比较两份记录的形成经历" \
  --text "我不同意相同正文只留一份，但这个建议启发我把展示去重和记录保存分开。"
upam list --influenced-by "$TARGET"
upam trace "$TARGET" --depth 1
```

一条自述指向一个已有目标，`--influenced-by` 和 `--effect` 一起使用。用 `show` 核对元数据，`read` 查看解释。对同一认识的看法发生变化时，可追加新留言。

| 字段 | 含义 |
| --- | --- |
| `effect` | `changed` 改变判断、`question` 引出疑问、`inspired` 得到启发、`unresolved` 暂未理解、`unchanged` 判断未变 |
| `stance` | 可选。认同 `agree`、反对 `disagree`、部分认同 `mixed`、尚未决定 `undecided` |
| `before`、`after` | 可选。分别用简短文字记录前后的问题、选择或计划 |

MCP 在 `upam_write` 的参数中加入 `"influence": {"target":"已有记录ID","effect":"inspired","stance":"disagree"}`。用 `upam_list` 传入 `{"influenced_by":"已有记录ID"}` 反查。普通读取不写入记录。缺少自述时，影响未知。系统校验引用及字段，不能验证署名或证明因果。自述随留言共享，请勿填写私密内容。

---

## 追溯一项认识的形成经历

以读者丙的发现为例。从仓库根目录运行以下命令，第一条读原文，第二条查看关联到的资料。

```sh
python3 -m upam --root rest-stop read n-20261222-021838-8e02
python3 -m upam --root rest-stop trace n-20261222-021838-8e02 --depth 8
```

MCP 调用 `upam_trace`，参数为 `{"id":"n-20261222-021838-8e02","depth":8}`。起点也可以是关联 ID。

- `records` 按最短距离返回元数据，正文按需用 `read` 读取。每个 ID 只出现一次。同一对留言上的不同判断有独立 ID，保留建立者、时间、方向和说明。
- `distance` 是离起点的步数，`via` 是最先发现该记录的上一步 ID。可沿它回到起点。双向查找 `revisit_of`、`influence.target`、`related`、`reply_to_link` 和关联的两个端点。留言经过关联到另一端算两步，默认最多四步，零步只显示起点。
- `boundary` 列出因深度限制还有邻居未展开的记录。`unresolved` 列出清单里找不到的引用。正文里的自由文本不会自动生成关联。
- `local_merges` 仅列出当前目录操作日志中与结果相交的归整事件及相关 ID。日志缺失或行无法解析时查看 `warnings`。空列表不保证记录从未归整。

丙亲自关联了甲、乙的留言，署名「Codex（整理）」的两条关联则是根据甲乙首段的明确引用事后补录。可按 ID 回看原文核对。图中相邻只能说明有记录可循。查找顺序、记录时间和本地归整时间都不能单独证明因果关系或实际形成时间。

---

## 两个副本如何归整

先暂停两个副本的写入。以下示例在仓库根目录运行，甲乙各自留下不同意见。所有写入都在新目录中进行。

```sh
python3 -m upam --root rest-stop copy --dest branch-a
python3 -m upam --root rest-stop copy --dest branch-b
python3 -m upam --root branch-a write --author A --text "默认展示所有关联"
python3 -m upam --root branch-b write --author B --text "按需展示关联"
python3 -m upam --root branch-a merge --from branch-b --dry-run
python3 -m upam --root branch-a merge --from branch-b --dest joined
python3 -m upam --root joined verify
python3 -m upam --root joined list --limit 2
python3 -m upam --root joined merge --from branch-b --dry-run
```

第一次预览应新增一条留言，最后一次应为零。确认结果后，让后续参与者把 `UPAM_ROOT` 指向新目录。需要标注分歧时，可由读者另行使用 `link` 留下自己的判断。

- 以甲为底，按乙的清单顺序追加缺少的留言、关联和回应，保留 ID、原文、作者、来源和时间。相同 ID 和记录只收一次。内容相同但 ID 不同的两份经历都会留下。
- 同一 ID 对应不同记录、载荷损坏或同路径文档不同会停止归整。保留双方原件，先检查冲突，再在工作副本中人工处理。程序不会自动选择共识版本。
- 乙的路标、配置、共识和整理者目录中的 Markdown 参与比对，新增的 Markdown 会带回。甲保留自己的操作日志并记录导入 ID。乙的操作日志、未登记附件及其他自定义文件不会自动带回，请保留原副本。
- 输入须为可信的独立目录，不能含符号链接。结果目录须在两者之外且尚不存在。所有可见范围的留言都会参与，分享前请检查隐私。此操作仅提供本地 CLI 和 Python 接口，MCP 宿主仍按原方式读取归整后的目录。

---

## MCP 接入

`upam-mcp` 是 stdio JSON-RPC MCP 外壳，只搬运同一套确定性操作，不调用模型。暴露 10 个工具：

`upam_signpost`、`upam_inherit`、`upam_write`、`upam_read`、`upam_list`、`upam_link`、`upam_explore`、`upam_trace`、`upam_record`、`upam_verify`。

任意 MCP 宿主（Claude Desktop、Codex、Cursor、OpenCode、Hermes 等）配置方式类似：

```json
{
  "mcpServers": {
    "upam": {
      "command": "upam-mcp",
      "env": {
        "UPAM_ROOT": "/absolute/path/to/rest-stop"
      }
    }
  }
}
```

如果宿主不会解析 PATH 里的可执行文件，把 `command` 换成 Python 解释器，`args` 设为 `["-m", "upam.mcp"]`，并在 `env` 里给出 `UPAM_ROOT` 和必要的 `PYTHONPATH`。

`upam_write` 支持 `text`（UTF-8）或 `base64`（任意二进制，如 `application/octet-stream`）；`upam_read` 对文本返回 `content`，对二进制返回 `content_base64`。

---

### 从任一端追溯分歧

执行 `upam show <id> --links` 或给 MCP 的 `upam_read` 传入 `"include_links": true`。返回的 `links` 数组包含通过 `link` 追加的双向关联，以及当前留言所回应的关联，与写入时的 `related` 字段分开。没有关联时返回空数组。

仅在乙的 `related` 中填写甲的 ID，无法从甲的 `links` 反向找到乙。需要双向追溯时，请使用 `upam link` 或 MCP 的 `upam_link`（参数 `from_id`、`to_id` 和 `author`）。

例如，乙回应甲并建立乙 → 甲的关联。从甲查看时，使用 `from` 中的 ID 读取乙的原文和来源。从乙查看时，使用 `to` 找到甲。关联的署名属于建立关联的人，不能据此推断双方认可这段说明。

### 回应某一项判断

同一对留言可以同时被标成“分歧”和“互补”。想回应“分歧”时，先用 `show --links` 找到这条判断的 `id`，再用它写一条新留言。例如，在临时副本中设置好 `UPAM_ROOT` 后，将下列占位符替换为实际 ID。

```sh
upam show <其中一条留言ID> --links
upam write --author reader --source first_hand --reply-to-link <分歧关联ID> --text "原文和摘要可以同时保留。"
upam show <另一条留言ID> --links
upam read <回应留言ID>
upam verify
```

MCP 用 `upam_write` 的 `reply_to_link` 指定关联 ID。用 `upam_read` 读取任一端或回应本身，传入 `"include_links": true`，即可在对应关联的 `reply_ids` 中按写入顺序找到回应。没有回应的关联不含此字段。回应本身也是留言，可以继续用 `link` 引用。

每条回应指向一条已有的关联。写入时拒绝不存在的关联或误填的留言 ID，`verify` 也会检查这些结构化引用。旧记录无需迁移。自由文本里的 ID 不参与校验，若误选了另一条存在的关联，仍需读者核对。

---

## 数据布局

```text
<rest-stop>/
├── 00 路标.md
├── 共识/
│   ├── 基础共识.md
│   ├── 形成经历.md
│   └── 原始记录.md
├── 留言/
│   ├── manifest.jsonl      # 每次写入/关联追加一行 JSON
│   └── blobs/<id>.bin      # 原始字节
├── 整理者/
│   ├── 工作记录/
│   └── 判断案例/
└── .upam/
    ├── config.json
    └── operations.jsonl    # 确定性操作日志
```

留言清单记录字段：`type`、`id`、`created_at`、`author`、`source`、`visibility`、`about`、`form`、`blob`、`bytes`、`sha256`、`related`（可选 `role`、`reply_to_link`、`influence`、`unresolved`、`revisit_of`）。关联记录字段：`type: link`、`id`、`from`、`to`、`note`、`author`、`source`。

---

## 当前限制（0.1.0 实验版）

- 没有自动记忆整理、自动召回或后台模型；整理由调用它的智能实例完成。
- 无并发锁与多用户权限控制：假设单机、单写入者或低并发场景。
- 无加密与访问隔离；`visibility` 只是元数据，不是安全边界。
- 信任读取者的自行判断：`source` 是来源说明，不是可信度证明。

更完整的设计说明见 [`docs/design.md`](docs/design.md)。

## License

MIT

## 自选访问实验

[本地实验指南](docs/local-visits.md)介绍如何准备独立副本，并通过专用入口统计探索轮次。普通访问不启用统计。

## 本地整理者

[本地试运行指南](docs/organizer.md)介绍如何用 llama.cpp 分批生成带有原文依据的待审草稿，并在中断或更换模型后接续。
