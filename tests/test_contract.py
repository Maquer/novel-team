#!/usr/bin/env python3
"""v2 契约测试（设计文档 §7 输出契约 / §10 回归要求）。

锁定的契约：
1. novelkit.core.config.novel_team_root() 与 tools/project_guard.BASE_DIR 同源
2. CheckResult / GateReport 的 to_dict() 字段名锁定、可 JSON 序列化
3. Chapter.path 恒为绝对路径（相对路径/cwd 类 bug 从结构上消失）
4. 统一配置默认值：soft_min=2000（2026-10-01 评审决策升级，原 1500）、warn_above=3500（2026-10-03）、target=2500
5. CLI 的 stdout 为纯 JSON（无警告行混入）
"""
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

from novelkit.core.chapter import Chapter
from novelkit.core.config import Config, get_config, novel_team_root
from novelkit.core.results import CheckResult, GateReport, Severity, CheckStatus

PASS, FAIL = "✅", "❌"
failures = []


def check(name, cond, extra=""):
    print(f"{PASS if cond else FAIL} {name}" + ("" if cond else f" — {extra}"))
    if not cond:
        failures.append(name)


# 1. 路径同源
os.environ["NOVEL_TEAM_ROOT"] = "/tmp/contract-test-root"
import importlib
import project_guard
importlib.reload(project_guard)
check("NOVEL_TEAM_ROOT 设置时 novel_team_root()==BASE_DIR",
      novel_team_root() == project_guard.BASE_DIR,
      f"{novel_team_root()} vs {project_guard.BASE_DIR}")
del os.environ["NOVEL_TEAM_ROOT"]
importlib.reload(project_guard)
check("默认 novel_team_root()==BASE_DIR",
      novel_team_root() == project_guard.BASE_DIR)

# 2. 结果模型契约
r = CheckResult(check="ai_tone", status=CheckStatus.FAIL, severity=Severity.BLOCK,
                score=18.5, details=["d1"], suggestions=["s1"])
d = r.to_dict()
check("CheckResult 字段锁定",
      set(d.keys()) == {"check", "status", "severity", "score", "details", "suggestions", "raw"},
      str(set(d.keys())))
json.dumps(d)
check("CheckResult 可 JSON 序列化", True)

rep = GateReport(passed=False, will_block=True, p0_failures=[r],
                 chapter_file="/x.md", tier_1a_score=18.5)
rd = rep.to_dict()
check("GateReport 字段锁定",
      set(rd.keys()) == {"passed", "will_block", "chapter_file", "tier_1a_score",
                         "p0_failures", "p1_warnings", "p2_suggestions", "errors"})
json.dumps(rd)

# 3. Chapter.path 绝对
tmp = Path("/tmp/contract-chapter.md")
tmp.write_text("---\ntitle: t\n---\n正文内容\n", encoding="utf-8")
c = Chapter.load(str(tmp), novel_id="n")
check("Chapter.path 为绝对路径", c.path.is_absolute(), str(c.path))
check("Chapter.meta 解析", c.meta.get("title") == "t", str(c.meta))
check("Chapter.body 剥离 frontmatter", c.body == "正文内容", repr(c.body))
check("Chapter.char_count 口径", c.char_count() == 4, str(c.char_count()))

# 相对路径传入也 resolve
cwd = os.getcwd()
os.chdir("/tmp")
c2 = Chapter.load("contract-chapter.md", novel_id="n")
check("相对路径传入仍得绝对路径", c2.path.is_absolute() and c2.path == tmp)
os.chdir(cwd)

# 4. 配置默认值
cfg = Config()
check("soft_min=2000（2026-10-01 评审决策升级）", cfg.get("word_count", "soft_min") == 2000)
check("warn_above=3500（2026-10-03 评审决策）", cfg.get("word_count", "warn_above") == 3500)
check("target=2500", cfg.get("word_count", "target") == 2500)
check("ai_tone.threshold=15.0", cfg.get("ai_tone", "threshold") == 15.0)
check("ai_tone.block_at=16.0", cfg.get("ai_tone", "block_at") == 16.0)

# 5. stdout 纯 JSON
p = subprocess.run([sys.executable, str(REPO / "tools/wordcount-check.py"),
                    str(tmp), "--json"],
                   capture_output=True, text=True, cwd=str(REPO))
try:
    json.loads(p.stdout)
    pure = True
except Exception:
    pure = False
check("wordcount-check --json 的 stdout 为纯 JSON", pure, p.stdout[:120])
check("退出码语义（1194字<1500 → fail → 1）", p.returncode == 1, str(p.returncode))

# 6. 阻断回归（2026-12-01 审计#2）：低于硬下限的字数必须阻断
# 锁死：word_count 检查器对 <hard_min 标 fail+BLOCK，编排器阻断层必须据此 will_block。
# 修前 word_count 被静态表判成 P1，永不阻断（一边报 P0 一边判通过）。
from novelkit.pipeline.orchestrator import Orchestrator
_orch = Orchestrator(novel_id="__contract__", no_cache=True)

# 模拟 checks dict：word_count 失败（字数 400 < 1500），检查器已标 BLOCK
_checks = {
    "word_count": {"status": "fail", "severity": Severity.BLOCK,
                   "details": ["字数严重不足：400 < 硬底线 1500（必须重写）"]},
    "ai_tone": {"status": "pass", "severity": None, "details": []},
}
_blocked = not _orch._evaluate_results(_checks, flexible=False)
check("低于硬下限(400<1500) 必须阻断", _blocked, "word_count fail+BLOCK 应触发 will_block")
check("will_block 与 p0_failures 一致",
      _orch.last_evaluation.get("will_block") is True
      and len(_orch.last_evaluation.get("p0_failures", [])) >= 1,
      str(_orch.last_evaluation.get("will_block")))

# 对照：字数达标（P2 提示）不得阻断
_checks_ok = {
    "word_count": {"status": "warning", "severity": Severity.WARN,
                   "details": ["字数偏少：1800 < 软下限 2000"]},
}
_not_blocked = _orch._evaluate_results(_checks_ok, flexible=False)
check("仅软下限/提示级不阻断", _not_blocked is True,
      f"warning 级不应 will_block（got {_orch.last_evaluation.get('will_block')}）")

# 7. 缓存不碰撞（2026-12-01 审计#3）：不同章节绝不互相命中
from novelkit.pipeline.cache import CheckCache
_cc = CheckCache(Path("/tmp/contract-cache-test"))
_same = "同一段正文"
_ck1 = _cc.key(_same, "n", "write", False, {}, chapter_id="ch001.md")
_ck2 = _cc.key(_same, "n", "write", False, {}, chapter_id="ch007.md")
_ck1b = _cc.key(_same, "n", "write", False, {}, chapter_id="ch001.md")
check("不同章节(相同正文)缓存键不同", _ck1 != _ck2, "ch001 与 ch007 不应碰撞")
check("同章节缓存键稳定", _ck1 == _ck1b, "复算应一致")

print()
if failures:
    print("FAILURES:", failures)
    sys.exit(1)
print("全部通过")
