#!/usr/bin/env bash
set -e

MODEL_NAME="qwen2:1.5b"
OLLAMA_HOST_URL="http://127.0.0.1:11434"

echo "========== 启动 Ollama =========="

if command -v systemctl >/dev/null 2>&1; then
  echo "[1/4] 尝试使用 systemctl 启动 Ollama..."
  sudo systemctl start ollama || true
else
  echo "[1/4] 当前环境没有 systemctl，跳过 systemctl 启动。"
fi

echo "[2/4] 检查 Ollama 服务是否可访问..."

for i in {1..10}; do
  if curl -s "${OLLAMA_HOST_URL}/api/tags" >/dev/null 2>&1; then
    echo "Ollama 服务已启动。"
    break
  fi

  if [ "$i" -eq 1 ]; then
    echo "systemctl 未成功启动时，将尝试后台运行 ollama serve..."
    nohup ollama serve > /tmp/ollama.log 2>&1 &
  fi

  echo "等待 Ollama 服务启动... ${i}/10"
  sleep 2
done

if ! curl -s "${OLLAMA_HOST_URL}/api/tags" >/dev/null 2>&1; then
  echo "错误：Ollama 服务仍然不可访问。"
  echo "你可以查看日志："
  echo "  cat /tmp/ollama.log"
  echo "或者："
  echo "  sudo systemctl status ollama"
  exit 1
fi

echo "[3/4] 检查模型是否存在：${MODEL_NAME}"

if ! ollama list | awk '{print $1}' | grep -Fxq "${MODEL_NAME}"; then
  echo "未找到模型 ${MODEL_NAME}，开始下载..."
  ollama pull "${MODEL_NAME}"
else
  echo "模型 ${MODEL_NAME} 已存在。"
fi

echo "[4/4] 测试 Ollama 生成接口..."

curl -s "${OLLAMA_HOST_URL}/api/generate" \
  -H "Content-Type: application/json" \
  -d "{
    \"model\": \"${MODEL_NAME}\",
    \"prompt\": \"请用中文说一句：Ollama 本地模型启动成功。\",
    \"stream\": false
  }" | python3 -m json.tool

echo "========== Ollama 已可用 =========="
echo "API 地址：${OLLAMA_HOST_URL}/api/generate"
echo "模型名称：${MODEL_NAME}"