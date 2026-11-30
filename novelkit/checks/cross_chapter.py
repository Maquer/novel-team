"""跨章相似度检查插件（2026-12-01 审计#12 新增）。

P2 建议级，不阻断（与 cliche 同语义，fail → p2_suggestions 桶）。
防两类结构性重复——这是单章正则（cliche.py）看不到的：
1. 整章 15 字 shingle 重合度过高（复用上一章桥段/复述既有内容）
2. 开头句与上一章结尾句重复（接缝复读）

上一章定位：ctx.project_dir/chapters/ 下编号小于本章的最大编号文件
（文件名含 ch<数字>）。找不到上一章 → 附说明跳过，不算 error。
"""

import re

from novelkit.checks.base import Context, register
from novelkit.core.chapter import Chapter
from novelkit.core.results import CheckResult, CheckStatus, Severity


SHINGLE = 15          # shingle 粒度（字符）
SIM_WARN = 0.30       # shingle 重合率告警线（经验取值，设计决策）
SENT_SPLIT = re.compile(r"[。！？]")


def _shingles(text: str, n: int = SHINGLE) -> set:
    t = re.sub(r"\s+", "", text)
    return {t[i:i + n] for i in range(0, max(len(t) - n + 1, 0))}


def _sentences(text: str) -> list:
    return [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]


def _find_prev_chapter(chapter: Chapter, project_dir):
    """定位上一章：优先章节文件自身目录，退化 project_dir 及其父目录下的 chapters/

    ctx.project_dir 是代际 current 目录（novelkit.core.resolve），真实章节
    常在 projects/<id>/chapters/——三者都试，第一个存在的目录生效。
    """
    candidates = []
    if chapter.path is not None:
        candidates.append(chapter.path.parent)
    candidates.append(project_dir / "chapters")
    candidates.append(project_dir.parent / "chapters")
    for ch_dir in candidates:
        if not ch_dir.is_dir():
            continue
        m = re.search(r"ch(\d+)", chapter.path.name)
        if not m:
            return None
        cur = int(m.group(1))
        best, best_num = None, -1
        for f in ch_dir.glob("*.md"):
            mm = re.search(r"ch(\d+)", f.name)
            if not mm:
                continue
            n = int(mm.group(1))
            if n < cur and n > best_num:
                best, best_num = f, n
        if best is not None:
            return best
    return None


@register
class CrossChapterCheck:
    """跨章相似度检测（P2 建议级，不阻断）——审计#12 新增。"""

    name = "cross_chapter"
    default_severity = Severity.ADVICE

    def run(self, chapter: Chapter, ctx: Context) -> CheckResult:
        raw = {"status": "pass", "details": []}
        prev_path = _find_prev_chapter(chapter, ctx.project_dir)
        if not prev_path:
            raw["details"].append("无上一章可比（首章或文件名不含 ch<数字>），跳过")
        else:
            prev_body = Chapter.load(prev_path, ctx.novel_id).body

            # 1. 整章 shingle 重合率
            cur_sh, prev_sh = _shingles(chapter.body), _shingles(prev_body)
            if cur_sh:
                ratio = len(cur_sh & prev_sh) / len(cur_sh)
                raw["similarity"] = round(ratio, 4)
                if ratio >= SIM_WARN:
                    raw["details"].append(
                        f"与上一章 15 字片段重合率 {ratio:.0%}（阈值 {SIM_WARN:.0%}，疑似复用桥段/复述）")

            # 2. 接缝复读：开头两句 vs 上一章结尾两句（≥10 字才比，防误伤短句）
            prev_tail = set(_sentences(prev_body)[-2:])
            head = [s for s in _sentences(chapter.body)[:2] if len(s) >= 10]
            dup = [s for s in head if s in prev_tail]
            if dup:
                raw["details"].append(f"开头句与上一章结尾重复：『{dup[0][:20]}…』")

        hit = [d for d in raw["details"] if "跳过" not in d]
        if hit:
            raw["status"] = "fail"  # P2 gate：fail → p2_suggestions，不阻断

        status = {"pass": CheckStatus.PASS, "fail": CheckStatus.FAIL}.get(
            raw["status"], CheckStatus.PASS)
        return CheckResult(
            check=self.name,
            status=status,
            severity=self.default_severity,
            details=list(raw["details"]),
            raw=raw,
        )
