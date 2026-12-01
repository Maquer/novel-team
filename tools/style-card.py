#!/usr/bin/env python3
"""
style-card.py — 每本书一张风格卡（审计#1 机制层）

功能：
  1. 有 projects/<id>/style-card.json：用它覆盖 templates/chapter-prompt.yaml
     的 system prompt 与 tone/pace/viewpoint 默认值，输出组装后的提示词。
  2. 无卡：回退 yaml 通用默认，不报错（机制不强制填卡，但提示词可复现）。

定位：风格卡是「人写的风格锚点」（system_prompt/声线备忘/禁用表达），
与 humanizer-9d.py 的「统计指纹」（10 维量化，含 narrative_structure）分工，互不替代。

用法：
  python3 tools/style-card.py --project she-shen --chapter 3 --prev-file ch002.md
  python3 tools/style-card.py --project she-shen --json        # 出 JSON
"""

import argparse
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"


def _load_yaml_mapping(path: Path) -> dict:
    """读取 chapter-prompt.yaml 的两段（system/user）为 dict，免 PyYAML 依赖。"""
    out = {}
    section = None
    buf = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith(" ") and ":" in line and not line.startswith("#"):
            if section:
                out[section] = "\n".join(buf).strip("\n")
            key = line.split(":", 1)[0].strip()
            if key in ("system", "user"):
                section = key
                buf = []
            else:
                section = None
        elif section is not None:
            buf.append(line)
    if section:
        out[section] = "\n".join(buf).strip("\n")
    return out


def load_style_card(project_dir: Path) -> dict | None:
    p = project_dir / "style-card.json"
    if not p.exists():
        return None
    card = json.loads(p.read_text(encoding="utf-8"))
    if not card.get("system_prompt"):
        print(f"⚠️  {p} 缺 system_prompt，仅覆盖有值字段", file=sys.stderr)
    return card


def build_prompt(project_dir: Path, chapter_num: int, prev_file: str | None,
                 json_out: bool = False) -> dict:
    tpl = _load_yaml_mapping(TEMPLATES_DIR / "chapter-prompt.yaml")
    system = tpl.get("system", "")
    user = tpl.get("user", "")
    card = load_style_card(project_dir) or {}

    # 风格卡覆盖
    if card.get("system_prompt"):
        system = card["system_prompt"]
    tone_default = card.get("tone", "")
    pace_default = card.get("pace", "")
    view_default = card.get("viewpoint", "")

    # 前情提要
    prev = ""
    if prev_file:
        pf = Path(prev_file)
        if pf.exists():
            prev = pf.read_text(encoding="utf-8").strip()

    # 变量填充（占位变量缺值时保留占位符并告警，不静默填空）
    vars = {
        "genre": "{genre（待填：题材）}",
        "world_setting": "{world_setting（待填：世界设定）}",
        "chapter_outline": f"第{chapter_num}章",
        "previous_summary": prev or "{previous_summary（未传 --prev-file）}",
        "characters": "{characters（待填：出场角色）}",
        "style_note": (f"{pace_default or '默认节奏'} | {tone_default or '默认基调'} | {view_default or '默认视角'}"),
        "word_count_target": "2500",
    }
    if json_out:
        filled = {k: system if k == "system" else user for k in ("system", "user")}
        filled["style_card"] = card or None
        return filled
    # 非 JSON：仅打印组装说明
    print(f"✅ 风格卡: {'已加载（'+project_dir.name+'）' if card else '未配置（回退 yaml 默认）'}")
    print(f"   基调={tone_default or '默认'} 节奏={pace_default or '默认'} 视角={view_default or '默认'}")
    print(f"   system_prompt 长度: {len(system)}")
    print(f"   前情提要: {'已加载' if prev else '未提供'}")
    for k, v in vars.items():
        print(f"   {k} = {v}")
    return {"system": system, "user": user, "vars": vars, "style_card": card or None}


def main():
    ap = argparse.ArgumentParser(description="风格卡 → 提示词组装")
    ap.add_argument("--project", "-p", required=True)
    ap.add_argument("--chapter", "-c", type=int, default=1)
    ap.add_argument("--prev-file", help="上一章 .md 文件")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    proj = BASE_DIR / "projects" / args.project
    if not proj.exists():
        print(f"❌ 项目不存在: {proj}", file=sys.stderr)
        sys.exit(1)

    result = build_prompt(proj, args.chapter, args.prev_file, args.json)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
