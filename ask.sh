curl http://127.0.0.1:11434/api/generate -d '{
  "model": "qwen2:1.5b",
  "prompt": "1+1等于几",
  "stream": false
}'