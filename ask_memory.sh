#!/usr/bin/env bash

curl http://127.0.0.1:11434/api/chat -d '{
  "model": "qwen2:1.5b",
  "messages": [
    {
      "role": "user",
      "content": "我的第一个问题是：OSM语义是什么意思？"
    },
    {
      "role": "assistant",
      "content": "OSM语义是指利用OpenStreetMap中的POI标签，对轨迹停留点进行现实世界含义解释。"
    },
    {
      "role": "user",
      "content": "我上一个问题是什么？"
    }
  ],
  "stream": false
}'