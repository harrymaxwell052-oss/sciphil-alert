#!/bin/bash
set -eu
cd "$(dirname "$0")"
export TZ=Asia/Shanghai
export JALERT_PUSH_ENABLED=0
echo "正在从已有日报重建分类、筛选和收藏页面…"
python3 run.py --cards
echo "正在更新国际五刊和中文三刊；国际刊读取近30天，中文刊读取RSS当前条目。"
if python3 run.py --once --no-push; then
  open docs/index.html
else
  echo "更新失败。原有论文和网页保留，请把终端里的报错发给我。"
  open docs/index.html
fi
read -r -p "按回车关闭窗口…" _reply
