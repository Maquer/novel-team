# 风格卡（Style Card）

> 每本书一份，替换 chapter-prompt.yaml 的单一 system prompt，让全书声线可辨认。
> 2026-12-01 搭机制（审计#1）。

## 机制

- 位置：`projects/<project-id>/style-card.json`
- 有卡：章纲/提示词组装用卡的 system_prompt + tone/pace/voice 覆盖通用默认
- 无卡：回退 `templates/chapter-prompt.yaml` 的 system prompt + 默认参数，**不报错**
- 卡是声明式的（人写的风格锚点），不是统计指纹（指纹由 style-distiller 出，两者分工）

## 字段

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| book | str | ✅ | 书名 |
| system_prompt | str | ✅ | 替换 chapter-prompt.yaml system 段 |
| tone | str | ❌ | 基调（覆盖"情感基调"默认） |
| pace | str | ❌ | 节奏（覆盖"叙事节奏"默认） |
| viewpoint | str | ❌ | 视角 |
| voice_notes | str[] | ❌ | 声线备忘（供人读，不进自动判据） |
| reference_style | str | ❌ | 参考作者/作品（人读） |
| forbidden | str[] | ❌ | 全书禁用表达（补充 gate-check 黑名单） |
| updated | str | ❌ | 更新日期 |

## 示例（占位，内容待填）

```json
{
  "book": "（书名）",
  "system_prompt": "（替换 chapter-prompt.yaml 的 system 段，定义全书声线）",
  "tone": "",
  "pace": "",
  "viewpoint": "",
  "voice_notes": [],
  "reference_style": "",
  "forbidden": [],
  "updated": ""
}
```
