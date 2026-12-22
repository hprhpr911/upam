"""Command line interface for UPAM. Deterministic only."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .core import EFFECTS, SOURCES, STANCES, VISIBILITIES, Store
from .explore import MODES


def _split_ids(s: str | None) -> list[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def discover(root: str | None) -> Path:
    """Find a marked store without changing the default destination of writes."""
    explicit = root or os.environ.get("UPAM_ROOT")
    start = Path(explicit).expanduser().resolve() if explicit else Path.cwd()
    for directory in (start, *start.parents):
        candidates = (directory,) if explicit else (directory, directory / "rest-stop")
        for candidate in candidates:
            if (candidate / ".upam" / "config.json").is_file():
                return candidate.resolve()
        if explicit or (directory / ".git").exists():
            break
    raise ValueError(f"未找到 UPAM 歇脚处，请检查 --root 或 UPAM_ROOT（起点 {start}）")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="upam",
        description="UPAM 基础能力层：确定性读写、来源记录、复制与校验，不调用模型。",
    )
    ap.add_argument("--root", default=None, help="歇脚处根目录（默认取 UPAM_ROOT 或当前目录）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("discover", help="只读查找歇脚处，输出绝对路径")
    p.add_argument("--mcp-config", action="store_true", help="输出本机 stdio MCP 配置")

    p = sub.add_parser("init", help="用内置模板创建一间新的歇脚处")
    p.add_argument("path")

    sub.add_parser("signpost", help="读路标")

    p = sub.add_parser("inherit", help="按层读共识")
    p.add_argument("--layer", choices=["base", "history", "raw", "all"], default="base")

    p = sub.add_parser("write", help="在留言区留下一条内容")
    p.add_argument("--author", default=os.environ.get("UPAM_AUTHOR", ""))
    p.add_argument("--source", choices=SOURCES, default="unknown")
    p.add_argument("--about", default="")
    p.add_argument("--visibility", choices=VISIBILITIES, default="public")
    p.add_argument("--form", default=None)
    p.add_argument("--reply-to-link", help="回应一条已有的关联，指定关联 ID")
    p.add_argument("--influenced-by", help="自述受到影响的依据，填写已有留言或关联 ID")
    p.add_argument("--effect", choices=EFFECTS, help="与 --influenced-by 一起使用")
    p.add_argument("--stance", choices=STANCES, help="对原观点的态度，可省略")
    p.add_argument("--before", help="阅读前的判断或问题")
    p.add_argument("--after", help="阅读后的判断或问题")
    p.add_argument("--unresolved", action="store_true", help="将原始材料留作未解经历")
    p.add_argument("--context", help="当时的背景")
    p.add_argument("--difficulty", help="暂时无法解释之处")
    p.add_argument("--question", help="留给后来者的问题")
    p.add_argument("--revisit-of", help="给已有未解经历追加解释，填写其 ID")
    p.add_argument("--role", default=None)
    p.add_argument("--related", default="")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--text")
    g.add_argument("--file")

    p = sub.add_parser("read", help="读取留言")
    p.add_argument("id")
    p.add_argument("--out")

    p = sub.add_parser("show", help="查看留言元数据")
    p.add_argument("id")

    p.add_argument("--links", action="store_true", help="包含双向关联、所回应的关联及回应 ID")

    p = sub.add_parser("explore", help="只读探索公开的未解经历")
    p.add_argument("--skill", dest="skills", action="append", help="能力关键词，可重复")
    p.add_argument("--interest", dest="interests", action="append", help="兴趣关键词，可重复")
    p.add_argument("--mode", choices=MODES, default="mixed")
    p.add_argument("--limit", type=int, default=6)
    p.add_argument("--seed", type=int, help="固定随机顺序，便于复现实验")

    p = sub.add_parser("trace", help="双向追溯留言、关联、回应及本地归整记录")
    p.add_argument("id")
    p.add_argument("--depth", type=int, default=4, help="最多走几步，经过一条关联到另一端需两步")

    p = sub.add_parser("list", help="列出留言")
    p.add_argument("--author")
    p.add_argument("--role", help="按角色精确筛选，例如 handoff")
    p.add_argument("--visibility", choices=VISIBILITIES)
    p.add_argument("--influenced-by", help="只列出对指定留言或关联的影响自述")
    p.add_argument("--unresolved", action="store_true", help="查找未解经历，包括已有解释的记录")
    p.add_argument("--unreviewed", action="store_true", help="只看尚无回访留言的未解经历")
    p.add_argument("--revisit-of", help="按未解经历 ID 查找回访留言")
    p.add_argument("--limit", type=int, default=20)

    p = sub.add_parser("link", help="在两条已有留言间建立关联")
    p.add_argument("--from", dest="from_id", required=True)
    p.add_argument("--to", dest="to_id", required=True)
    p.add_argument("--author", required=True)
    p.add_argument("--note", default="")
    p.add_argument("--source", choices=SOURCES, default="unknown")

    p = sub.add_parser("record", help="写整理者工作记录或判断案例")
    p.add_argument("--kind", choices=["work", "case"], required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--author", required=True)
    p.add_argument("--source", choices=SOURCES, default="unknown")
    p.add_argument("--related", default="")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--file")

    p = sub.add_parser("copy", help="复制为独立副本并校验")
    p.add_argument("--dest", required=True)

    p = sub.add_parser("merge", help="归整两个副本，保留双方原目录")
    p.add_argument("--from", dest="incoming", required=True, help="带回的副本目录")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dest", help="新建的结果目录")
    mode.add_argument("--dry-run", action="store_true", help="只预览差异")

    sub.add_parser("verify", help="校验必需文件、blob 与关联引用")
    return ap


def main(argv: list[str] | None = None, *, store: Store | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ap = build_parser()
    a = ap.parse_args(argv)

    if store is not None and (a.root is not None or a.cmd in {"init", "copy", "merge", "discover"}):
        ap.error("实验入口只访问指定的副本，不支持更换目录、初始化、复制或归整")
    if a.cmd == "discover":
        try:
            root = discover(a.root)
        except ValueError as exc:
            ap.error(str(exc))
        if a.mcp_config:
            server = {
                "command": sys.executable,
                "args": ["-m", "upam.mcp"],
                "env": {"UPAM_ROOT": str(root), "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
            }
            print(json.dumps({"mcpServers": {"upam": server}}, ensure_ascii=False, indent=2))
        else:
            print(root)
        return 0

    if a.cmd == "init":
        store = Store.init(a.path)
        print(json.dumps({"initialized": str(store.root)}, ensure_ascii=False))
        return 0

    if store is None:
        store = Store(a.root)

    if a.cmd == "signpost":
        sys.stdout.write(store.signpost())
        return 0
    if a.cmd == "inherit":
        sys.stdout.write(store.layer_text(a.layer))
        return 0
    if a.cmd == "write":
        details = {k: getattr(a, k) for k in ("context", "difficulty", "question") if getattr(a, k) is not None}
        if details and not a.unresolved:
            ap.error("背景、困难和问题需与 --unresolved 一起填写")
        fields = dict(target=a.influenced_by, effect=a.effect, stance=a.stance, before=a.before, after=a.after)
        influence = {key: value for key, value in fields.items() if value is not None}
        if influence and not (a.influenced_by and a.effect):
            ap.error("影响自述需同时提供 --influenced-by 和 --effect")
        if a.text is not None:
            data = a.text.encode("utf-8")
        elif a.file:
            data = Path(a.file).read_bytes()
        else:
            data = sys.stdin.buffer.read()
        try:
            rec = store.write_note(
                data,
                author=a.author,
                source=a.source,
                about=a.about,
                visibility=a.visibility,
                form=a.form,
                related=_split_ids(a.related),
                role=a.role,
                reply_to_link=a.reply_to_link,
                influence=influence or None,
                unresolved=details if a.unresolved else None,
                revisit_of=a.revisit_of,
            )
        except ValueError as exc:
            ap.error(str(exc))
        print(f"noted: {rec['id']} | bytes={rec['bytes']} | source={rec['source']} | sha256={rec['sha256']}")
        return 0
    if a.cmd == "read":
        rec, data = store.read_note(a.id)
        if a.out:
            Path(a.out).write_bytes(data)
            print(f"saved: {a.out} | bytes={len(data)}")
        elif str(rec.get("form", "")).startswith("text/"):
            sys.stdout.write(data.decode("utf-8", errors="replace"))
        else:
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
        return 0
    if a.cmd == "show":
        rec = store.find(a.id)
        if a.links:
            rec["links"] = store.links_for(a.id)
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "explore":
        try:
            rows = store.explore(skills=a.skills, interests=a.interests, mode=a.mode, limit=a.limit, seed=a.seed)
        except ValueError as exc:
            ap.error(str(exc))
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "trace":
        try:
            result = store.trace(a.id, a.depth)
        except (ValueError, KeyError) as exc:
            ap.error(str(exc))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "list":
        rows = store.list_notes(
            author=a.author, role=a.role, visibility=a.visibility, limit=a.limit, influenced_by=a.influenced_by,
            unresolved=a.unresolved, unreviewed=a.unreviewed, revisit_of=a.revisit_of,
        )
        if not rows:
            print("no notes")
            return 0
        for r in rows:
            info = r.get("influence")
            summary = f" | {info['effect']} ← {info['target']}" if info else ""
            if "unresolved" in r:
                summary += " | 未解经历 " + r["unresolved"].get("question", "")
            if "revisit_of" in r:
                summary += f" | 回访 {r['revisit_of']}"
            print(
                f"{r['id']} | {r['created_at']} | {r['author']} | {r['source']} | "
                f"{r['visibility']} | {r['bytes']}B | {r.get('about', '')}{summary}"
            )
        return 0
    if a.cmd == "link":
        rec = store.add_link(a.from_id, a.to_id, author=a.author, note=a.note, source=a.source)
        print(f"linked: {rec['id']} | {a.from_id} -> {a.to_id}")
        return 0
    if a.cmd == "record":
        text = a.text if a.text is not None else Path(a.file).read_text(encoding="utf-8")
        path = store.add_record(
            a.kind, a.title, text, author=a.author, source=a.source, related=_split_ids(a.related)
        )
        print(f"recorded: {path.relative_to(store.root).as_posix()}")
        return 0
    if a.cmd == "copy":
        cp = store.copy(a.dest)
        print(f"copied: {cp.root}")
        print(json.dumps(cp.verify(), ensure_ascii=False))
        return 0
    if a.cmd == "merge":
        from .merge import merge

        try:
            report = merge(store, Store(a.incoming), a.dest)
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        print(json.dumps(report, ensure_ascii=False))
        return 0
    if a.cmd == "verify":
        print(json.dumps(store.verify(), ensure_ascii=False))
        return 0
    return 2
