#!/bin/bash
# 多模型并行改写/初稿（2026-12-01 审计#9/#10 改造）
#
# 用法：
#   ROLE=draft bash run_models.sh   # 初稿/改写：小模型并行发散（默认）
#   ROLE=key  bash run_models.sh    # 大纲/首章/关键章：强模型组
#   TEMPERATURE=0.9 bash run_models.sh   # 覆盖温度
#
# 采样说明（诚实边界）：
#   - minis-model-use run 当前只支持 --temperature（0.0-2.0），无 --top-p / --seed，
#     所以 top_p 0.95 与按章轮换 seed 暂时做不到，等 CLI 支持后再加。
#   - 初稿建议 0.9-1.0（发散），关键章定稿建议 0.7-0.8（收敛）。
#   - OpenRouter free tier 并发会触发限流，启动间隔加 2s。

DIR="/var/minis/shared/novel-team/multi-model"
INPUT="${INPUT:-$DIR/input.json}"
ROLE="${ROLE:-draft}"
TEMPERATURE="${TEMPERATURE:-}"

if [ "$ROLE" = "key" ]; then
  # 关键章组：非 flash 全量模型（模型名已对照 minis-model-use list 核实）
  MODELS=(
    "OpenAI 11/glm-5.3"
    "sensenova/glm-5.3"
    "Radeon Cloud/DeepSeek-V4-Flash"
  )
  TEMPERATURE="${TEMPERATURE:-0.8}"
else
  # 初稿组：4 路发散（2026-12-03 修：模型名对照 minis-model-use list 全量核实。
  # 旧配置 "OpenRouter/z.ai: GLM 5.3 Flash" 与 "OpenRouter/Agnes 2.5 Flash" 均已不存在
  # （Agnes 在 Agens_cn/OpenAI 5；GLM-5.3-Flash 在 Radeon Cloud）；
  # "Radeon Cloud/Qwen3.8-27B" 在限流名单（请求超时），换 sensenova 换 provider 发散。
  MODELS=(
    "Radeon Cloud/DeepSeek-V4-Flash"
    "Radeon Cloud/GLM-5.3-Flash"
    "Agens_cn/agnes-2.5-flash"
    "sensenova/sensenova-6.8-flash-lite"
  )
  TEMPERATURE="${TEMPERATURE:-0.95}"
fi

echo "[采样] ROLE=$ROLE TEMPERATURE=$TEMPERATURE（top_p/seed 暂不支持，见头注释）"
echo ""

# 并行调用（OpenRouter 模型启动前隔 2s，防 free tier 并发限流）
declare -A PIDS
LAST_PROVIDER=""
for i in "${!MODELS[@]}"; do
  IFS='/' read -r instance model <<< "${MODELS[$i]}"
  OUT="$DIR/output_${ROLE}_${i}.txt"
  if [ "$instance" = "OpenRouter" ] && [ -n "$LAST_PROVIDER" ]; then
    sleep 2
  fi
  echo "[$(date +%H:%M:%S)] 启动模型 $i: $instance / $model (T=$TEMPERATURE)"
  nohup minis-model-use run \
    --model "$model" \
    --provider "$instance" \
    --input "$INPUT" \
    --output "$OUT" \
    --max-tokens 4096 \
    --temperature "$TEMPERATURE" \
    > "$DIR/log_${ROLE}_${i}.txt" 2>&1 &
  PIDS[$i]=$!
  LAST_PROVIDER="$instance"
done

echo ""
echo "[$(date +%H:%M:%S)] ${#MODELS[@]}个模型已并行启动，等待完成..."
echo ""

# 等待所有完成
FAIL=0
for i in "${!PIDS[@]}"; do
  wait ${PIDS[$i]}
  RC=$?
  if [ $RC -eq 0 ]; then
    SIZE=$(wc -c < "$DIR/output_${ROLE}_${i}.txt" 2>/dev/null || echo 0)
    echo "[$(date +%H:%M:%S)] 模型 $i 完成 (PID=${PIDS[$i]}, rc=$RC, size=${SIZE}B)"
  else
    echo "[$(date +%H:%M:%S)] 模型 $i 失败 (PID=${PIDS[$i]}, rc=$RC)"
    FAIL=$((FAIL+1))
  fi
done

echo ""
echo "[$(date +%H:%M:%S)] 全部完成。失败: $FAIL/${#MODELS[@]}"
echo ""
echo "=== 输出文件 ==="
for i in "${!MODELS[@]}"; do
  IFS='/' read -r instance model <<< "${MODELS[$i]}"
  SIZE=$(wc -c < "$DIR/output_${ROLE}_${i}.txt" 2>/dev/null || echo 0)
  echo "  模型${i} ($model): ${SIZE}B"
done
