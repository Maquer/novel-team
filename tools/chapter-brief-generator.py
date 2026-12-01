#!/usr/bin/env python3
"""
chapter-brief-generator.py — 单章细纲生成器（Phase 4）

功能：
  根据全卷细纲 + 世界核心逻辑 + 角色档案，生成每章的写作指令。

使用：
  # 生成第 N 章细纲
  python3 tools/chapter-brief-generator.py \\
    --project helper-creator \\
    --chapter 1

  # 批量生成第一卷全部细纲
  python3 tools/chapter-brief-generator.py \\
    --project helper-creator \\
    --volume 1 \\
    --batch

  # 查看帮助
  python3 tools/chapter-brief-generator.py --help
"""

import argparse
import json
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional


BASE_DIR = Path("/var/minis/shared/novel-team")
TEMPLATES_DIR = BASE_DIR / "templates"


def get_project_dirs(project_id: str) -> Dict[str, Path]:
    """解析项目路径"""
    new_path = BASE_DIR / "novel-team" / "projects" / project_id
    old_path = BASE_DIR / "projects" / project_id
    
    if new_path.exists():
        return {
            "root": new_path,
            "world": new_path / "world",
            "outline": new_path / "outline",
            "characters": new_path / "characters",
            "chapters": new_path / "chapters",
        }
    elif old_path.exists():
        return {
            "root": old_path,
            "world": old_path / "world",
            "outline": old_path / "outline",
            "characters": old_path / "characters",
            "chapters": old_path / "chapters",
        }
    else:
        print(f"❌ 项目 '{project_id}' 不存在", file=sys.stderr)
        sys.exit(1)


def load_json(path: Path) -> Optional[Dict]:
    """安全加载 JSON 文件"""
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"⚠️ JSON 解析失败 {path}: {e}", file=sys.stderr)
        return None


def load_yaml_simple(path: Path) -> Optional[Dict]:
    """简单 YAML 解析（不依赖 pyyaml）"""
    if not path.exists():
        return None
    
    result = {}
    current_key = None
    current_list = None
    current_dict = None
    indent_stack = []
    
    with open(path, encoding="utf-8") as f:
        for line in f:
            stripped = line.rstrip()
            if not stripped or stripped.startswith("#"):
                continue
            
            # 计算缩进级别
            indent = len(line) - len(line.lstrip())
            
            # 列表项
            if stripped.lstrip().startswith("- "):
                value = stripped.lstrip()[2:].strip()
                if current_list is not None:
                    # 处理字典项 (- key: value)
                    if ": " in value:
                        k, v = value.split(": ", 1)
                        if current_dict is None:
                            current_dict = {}
                        current_dict[k.strip()] = v.strip()
                    else:
                        current_list.append(value)
                continue
            
            # 键值对
            if ": " in stripped:
                key, value = stripped.split(": ", 1)
                key = key.strip()
                value = value.strip()
                
                # 弹出缩进栈
                while indent_stack and indent_stack[-1][1] >= indent:
                    indent_stack.pop()
                
                if indent_stack:
                    parent_key, parent_obj = indent_stack[-1]
                    if isinstance(parent_obj, dict):
                        if value == "" or value is None:
                            # 开始嵌套结构
                            new_dict = {}
                            parent_obj[key] = new_dict
                            indent_stack.append((key, new_dict))
                            current_dict = new_dict
                            current_list = None
                        else:
                            parent_obj[key] = value
                else:
                    result[key] = value
                    if value == "":
                        new_dict = {}
                        result[key] = new_dict
                        indent_stack.append((key, new_dict))
                        current_dict = new_dict
                    else:
                        current_dict = None
                        current_list = None
                
                current_key = key
                continue
            
            # 纯键（值为空，等待子项）
            if stripped.strip().endswith(":"):
                key = stripped.strip()[:-1].strip()
                result[key] = {}
                indent_stack.append((key, result[key]))
                current_key = key
                current_dict = result[key]
                current_list = None
    
    return result


def load_world_logic(project_dirs: Dict) -> Dict:
    """加载世界核心逻辑"""
    logic_path = project_dirs["world"] / "core-logic.md"
    laws_path = project_dirs["world"] / "iron-laws.md"
    
    logic = {}
    if logic_path.exists():
        content = logic_path.read_text(encoding="utf-8")
        # 简单提取各节内容
        sections = re.split(r"\n## ", content)
        for section in sections:
            if section.strip():
                lines = section.split("\n")
                title = lines[0].strip()
                body = "\n".join(lines[1:]).strip()
                logic[title] = body
    
    laws = {}
    if laws_path.exists():
        content = laws_path.read_text(encoding="utf-8")
        # 提取铁律表格
        law_rows = re.findall(r"\| (IL\d+|SL\d+|CL\d+|PL\d+|TL\d+) \|([^|]+)\|([^|]+)\|", content)
        for row in law_rows:
            laws[row[0]] = {"content": row[1].strip(), "consequence": row[2].strip()}
    
    return {"logic": logic, "laws": laws}


def load_characters(project_dirs: Dict) -> Dict:
    """加载角色档案"""
    characters = {}
    char_dir = project_dirs["characters"]
    if not char_dir.exists():
        return characters
    
    for f in char_dir.glob("*.json"):
        data = load_json(f)
        if data and "name" in data:
            characters[data["name"]] = data
    
    return characters


def load_volume_brief(project_dirs: Dict, volume_num: int) -> Optional[Dict]:
    """加载卷级细纲"""
    brief_path = project_dirs["outline"] / f"vol-{volume_num:03d}-brief.yaml"
    if not brief_path.exists():
        # 尝试无零填充格式
        brief_path = project_dirs["outline"] / f"vol-{volume_num}-brief.yaml"
    
    if not brief_path.exists():
        return None
    
    return load_yaml_simple(brief_path)


def load_outline_nodes(project_dirs: Dict) -> Optional[Dict]:
    """加载 outline.json（节点图格式：work/volume/chapter）"""
    path = project_dirs["outline"] / "outline.json"
    if not path.exists():
        return None
    data = load_json(path)
    return data.get("nodes") if data else None


def node_to_chapter(node: Dict) -> Dict:
    """outline.json 章节节点 → 细纲章节数据（映射，不虚构）"""
    kps = node.get("key_points") or []
    thrill = "未标注"
    for kp in kps:
        m = re.search(r"L(\d)", kp)
        if m:
            thrill = f"L{m.group(1)}"
            break
    hooks = [kp for kp in kps if "钩" in kp]
    # thrill 行（"爽点级 L2"）只供爽点层级提取，不进信息揭示（映射会把它误塞进"读者知道"栏）
    reveals = [kp for kp in kps if "钩" not in kp and not re.search(r"L\d", kp)]
    return {
        "chapter": int(node["node_id"].split("-")[1]),
        "title": node.get("title", "待定"),
        "scene": "待定",
        "characters": node.get("characters") or [],
        "conflict": node.get("summary", "待定"),
        "thrill_level": thrill,
        "info_reveal": "\n".join(reveals) if reveals else node.get("summary", "待定"),
        "hook": "\n".join(hooks) if hooks else "待定",
        "word_count_target": node.get("word_count_target") or None,
    }


def volume_from_outline(outline_nodes: Optional[Dict], volume_num: int, fallback_ch: int) -> Optional[Dict]:
    """从 outline.json 卷节点构造 volume_brief（yaml 缺失时的数据源）"""
    if not outline_nodes:
        return None
    vol_id = f"vol-{volume_num:03d}"
    vol_node = outline_nodes.get(vol_id)
    if not vol_node:
        return None
    chs = sorted(
        int(k.split("-")[1])
        for k, v in outline_nodes.items()
        if v.get("level") == "chapter" and v.get("parent_id") == vol_id
    )
    rng = [chs[0], chs[-1]] if chs else [fallback_ch, fallback_ch]
    return {
        "volume": {"id": str(volume_num), "title": vol_node.get("title", ""), "chapter_range": rng},
        "chapters": [],
    }


def ensure_critical_data(characters: Dict, world_logic: Dict, allow_partial: bool, where: str) -> None:
    """关键字段缺失即报错（2026-12-01 审计#4：不静默发"待定"版）"""
    missing = []
    if not characters:
        missing.append("characters/ 角色档案为空（人物小传待补）")
    if not world_logic.get("laws"):
        missing.append("world/iron-laws.md 未解析出任何铁律表")
    if missing and not allow_partial:
        print(f"❌ [{where}] 关键数据缺失，拒绝生成静默待定版：", file=sys.stderr)
        for m in missing:
            print(f"   - {m}", file=sys.stderr)
        print("   补齐后重跑，或加 --allow-partial 明确接受骨架。", file=sys.stderr)
        sys.exit(2)


def generate_chapter_brief(
    chapter_num: int,
    volume_brief: Dict,
    world_logic: Dict,
    characters: Dict,
    project_dirs: Dict,
    outline_nodes: Optional[Dict] = None,
    allow_partial: bool = False,
) -> str:
    """生成单章细纲"""
    today = datetime.now().strftime("%Y-%m-%d")
    
    # 章节数据解析：卷细纲 yaml → outline.json → 报错（不静默造"待定"）
    chapters = (volume_brief or {}).get("chapters", [])
    chapter_data = None
    for ch in chapters:
        if ch.get("chapter") == chapter_num:
            chapter_data = ch
            break
    
    data_source = "vol-brief.yaml"
    if not chapter_data and outline_nodes:
        node = outline_nodes.get(f"ch-{chapter_num:04d}")
        if node and node.get("level") == "chapter":
            chapter_data = node_to_chapter(node)
            data_source = "outline.json"
    
    if not chapter_data:
        if not allow_partial:
            print(
                f"❌ 第{chapter_num}章在大纲中不存在（vol-brief.yaml 与 outline.json 均无此章）。\n"
                f"   静默生成\"待定\"细纲已被禁止（2026-12-01 审计#4）。\n"
                f"   请先补大纲，或加 --allow-partial 明确接受全待定骨架。",
                file=sys.stderr,
            )
            sys.exit(2)
        chapter_data = {
            "chapter": chapter_num,
            "title": f"第{chapter_num}章",
            "scene": "待定",
            "characters": [],
            "conflict": "待定",
            "thrill_level": "未标注",
            "info_reveal": "待定",
            "hook": "待定",
        }
        data_source = "骨架（--allow-partial）"
    
    # 提取关键信息
    title = chapter_data.get("title", f"第{chapter_num}章")
    scene = chapter_data.get("scene", "待定")
    thrill = chapter_data.get("thrill_level", "L1")
    hook = chapter_data.get("hook", "待定")
    
    # 角色信息
    char_list = chapter_data.get("characters", [])
    char_details = []
    for name in char_list:
        if name in characters:
            char_details.append({
                "name": name,
                "realm": characters[name].get("realm", "未知"),
                "reason": characters[name].get("role_in_chapter", "出场"),
            })
    
    # 铁律约束
    law_table = []
    for law_id, law_data in world_logic["laws"].items():
        law_table.append(f"- **{law_id}**: {law_data['content']} → {law_data['consequence']}")
    law_block = "\n".join(law_table) if law_table else "⚠️ 未加载到任何铁律——请先补齐 world/iron-laws.md（IL/SL/CL/PL/TL 表格）"
    
    word_target = chapter_data.get("word_count_target")
    word_target = f"{word_target}字（来自大纲）" if word_target else "2000-3000字（大纲未设 word_count_target，取默认）"
    
    # 生成细纲
    brief = f"""# 第{chapter_num}章细纲：《{title}》

> 生成日期：{today}
> 所属卷：第{volume_brief.get('volume', {}).get('id', '1')}卷（{volume_brief.get('volume', {}).get('chapter_range', [chapter_num, chapter_num])}章）
> 爽点层级：{thrill}
> 字数目标：{word_target}
> 数据来源：{data_source}

## 基础信息
- **章节**：{chapter_num}
- **标题**：{title}
- **场景**：{scene}
- **出场角色**：{', '.join(char_list) if char_list else '待定'}

## 出场角色详情
| 角色 | 境界 | 在场理由 | 本章变化 |
|------|------|---------|---------|
"""
    
    for c in char_details:
        brief += f"| {c['name']} | {c['realm']} | {c['reason']} | 待定 |\n"
    
    if not char_details:
        brief += "\n（⚠️ characters/ 无角色档案，角色详情待补——请先填 projects/<id>/characters/*.json）\n"
    
    brief += f"""
## 核心冲突
{chapter_data.get('conflict', '待定')}

## 爽点设计
- **层级**：{thrill}
- **压抑点**：待定（根据冲突设计）
- **释放点**：待定（根据冲突设计）
- **余韵**：待定

## 信息揭示
- **读者知道**：{chapter_data.get('info_reveal', '待定')}
- **角色知道**：待定
- **信息差**：待定

## 章末钩子
{hook}

## 世界铁律（来自 world/iron-laws.md，逐条生效）
{law_block}

## 写作禁忌（通用项；项目专属禁忌以铁律为准）
- 场景过渡需自然（禁止硬切）
- 角色只能知道它该知道的信息

## 场景过渡要求
- **上一章结尾**：待定（查看 ch{chapter_num-1}.md）
- **本章开头衔接**：待定
- **切换点**：待定

## 创作指令
基于以上细纲，创作本章正文。要求：
1. 开篇钩子：前100字内建立吸引力
2. 节奏紧凑：每段有推进，无拖沓
3. 对话自然：潜台词>直白表达
4. 过渡连贯：场景切换有桥段
5. 符合铁律：不违反任何 IL/SL/CL/PL/TL 规则

---
*细纲生成完毕，开始创作。*
"""
    
    return brief


def cmd_generate(args):
    """生成单章细纲"""
    project_dirs = get_project_dirs(args.project)
    
    # 加载依赖数据
    world_logic = load_world_logic(project_dirs)
    characters = load_characters(project_dirs)
    outline_nodes = load_outline_nodes(project_dirs)
    
    # 确定卷号
    volume_num = args.volume if args.volume else 1
    
    # 加载卷细纲：优先 yaml，退回 outline.json 卷节点
    volume_brief = load_volume_brief(project_dirs, volume_num)
    if not volume_brief:
        volume_brief = volume_from_outline(outline_nodes, volume_num, args.chapter)
    if not volume_brief and not args.allow_partial:
        print(
            f"❌ 无大纲数据源：outline/vol-{volume_num:03d}-brief.yaml 缺失，"
            f"outline/outline.json 也缺失或无 vol-{volume_num:03d} 卷节点。\n"
            f"   先补大纲，或加 --allow-partial 明确接受骨架。",
            file=sys.stderr,
        )
        sys.exit(2)
    volume_brief = volume_brief or {
        "volume": {"id": str(volume_num), "chapter_range": [args.chapter, args.chapter]},
        "chapters": []
    }
    
    ensure_critical_data(characters, world_logic, args.allow_partial, "generate")
    
    # 生成细纲
    brief = generate_chapter_brief(
        args.chapter,
        volume_brief,
        world_logic,
        characters,
        project_dirs,
        outline_nodes=outline_nodes,
        allow_partial=args.allow_partial,
    )
    
    # 输出
    if args.output:
        out_path = Path(args.output)
    else:
        out_path = project_dirs["outline"] / f"ch-{args.chapter:03d}-brief.md"
    
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(brief, encoding="utf-8")
    
    print(f"✅ 已生成: {out_path}")
    print(f"   字数: {len(brief)} 字符")
    print(f"   章节: 第{args.chapter}章 《{brief.split('《')[1].split('》')[0] if '《' in brief else '未知'}》")


def cmd_batch(args):
    """批量生成卷内全部细纲"""
    project_dirs = get_project_dirs(args.project)
    
    # 加载依赖数据
    world_logic = load_world_logic(project_dirs)
    characters = load_characters(project_dirs)
    outline_nodes = load_outline_nodes(project_dirs)
    
    ensure_critical_data(characters, world_logic, args.allow_partial, "batch")
    
    # 加载卷细纲：优先 yaml，退回 outline.json 卷节点
    volume_brief = load_volume_brief(project_dirs, args.volume)
    if not volume_brief:
        volume_brief = volume_from_outline(outline_nodes, args.volume, 1)
    if not volume_brief:
        print(
            f"❌ 未找到 vol-{args.volume:03d}-brief.yaml，outline.json 也无 vol-{args.volume:03d} 卷节点",
            file=sys.stderr,
        )
        sys.exit(2)
    
    # 确定章节范围
    chapter_range = volume_brief.get("volume", {}).get("chapter_range", [1, 30])
    start, end = chapter_range[0], chapter_range[1]
    
    # 加载已有细纲（避免覆盖）
    existing = set()
    outline_dir = project_dirs["outline"]
    for f in outline_dir.glob("ch-*-brief.md"):
        match = re.search(r"ch-(\d+)-brief", f.name)
        if match:
            existing.add(int(match.group(1)))
    
    print(f"📝 批量生成第{args.volume}卷细纲（Ch{start}~Ch{end}）")
    print(f"   已有细纲: {existing}")
    print()
    
    generated = 0
    skipped = 0
    
    for ch_num in range(start, end + 1):
        if ch_num in existing and not args.force:
            print(f"  ⏭️  Ch{ch_num:03d} 已存在，跳过（加 --force 强制覆盖）")
            skipped += 1
            continue
        
        brief = generate_chapter_brief(
            ch_num,
            volume_brief,
            world_logic,
            characters,
            project_dirs,
            outline_nodes=outline_nodes,
            allow_partial=args.allow_partial,
        )
        
        out_path = outline_dir / f"ch-{ch_num:03d}-brief.md"
        out_path.write_text(brief, encoding="utf-8")
        print(f"  ✅  Ch{ch_num:03d} → {out_path.name}")
        generated += 1
    
    print()
    print(f"✅ 完成：生成 {generated} 个，跳过 {skipped} 个")


def main():
    parser = argparse.ArgumentParser(
        description="单章细纲生成器（Phase 4）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  # 生成第1章细纲
  python3 tools/chapter-brief-generator.py --project helper-creator --chapter 1
  
  # 批量生成第1卷全部细纲
  python3 tools/chapter-brief-generator.py --project helper-creator --volume 1 --batch
  
  # 强制覆盖已有细纲
  python3 tools/chapter-brief-generator.py --project helper-creator --chapter 1 --force
  
  # 数据缺失时仍要骨架（显式承认，输出会带"待定"标记）
  python3 tools/chapter-brief-generator.py --project she-shen --chapter 3 --allow-partial
        """
    )
    
    parser.add_argument("--project", "-p", required=True, help="项目 ID")
    parser.add_argument("--chapter", "-c", type=int, help="章节号（单独生成时用）")
    parser.add_argument("--volume", "-v", type=int, default=1, help="卷号（批量生成时用）")
    parser.add_argument("--batch", "-b", action="store_true", help="批量生成整卷细纲")
    parser.add_argument("--output", "-o", help="输出路径")
    parser.add_argument("--force", "-f", action="store_true", help="强制覆盖已有细纲")
    parser.add_argument(
        "--allow-partial", action="store_true",
        help="角色/铁律/章节数据缺失时仍生成骨架（默认报错退出，防静默'待定'版）"
    )
    
    args = parser.parse_args()
    
    if not args.chapter and not args.batch:
        parser.error("必须指定 --chapter 或 --batch")
    
    if args.batch:
        cmd_batch(args)
    else:
        cmd_generate(args)


if __name__ == "__main__":
    main()
