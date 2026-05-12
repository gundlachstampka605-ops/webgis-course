# WebGIS 手机轨迹个人画像系统

基于 GeoJSON 手机轨迹、FastAPI、SQLite、GeoPandas/Shapely 和本地 Ollama 的课程项目原型。

## 当前版本能力

- `GET /api/health`：服务健康检查
- `POST /api/upload/geojson`：上传 Point FeatureCollection 或 LineString + timestamps
- `POST /api/analyze/{dataset_id}`：轨迹清洗、停留点识别、DBSCAN 聚类、画像指标生成
- `GET /api/layers/{analysis_id}/{layer_name}`：读取 `raw`、`cleaned`、`cleaned_points`、`stays`、`clusters`、`poi`
- `GET /api/profile/{analysis_id}`：读取结构化画像 JSON
- `POST /api/profile/{analysis_id}/report`：调用 Ollama 生成报告；不可用时返回 fallback 报告

## 启动后端

推荐直接使用脚本：

```bash
./启动后端.sh
```

或使用原始命令：

```bash
python3 -m pip install --user -r requirements.txt
cd backend
PYTHONPATH=. python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

浏览器访问：

```text
http://localhost:8000/docs
```

## 预览前端

当前可直接运行的前端位于中文目录：

```text
前端页面/
```

启动后端后，再开一个终端运行：

```bash
./启动前端.sh
```

或使用原始命令：

```bash
cd /home/hongshao/projects/webgis-profile/前端页面
python3 -m http.server 5173 --bind 0.0.0.0
```

浏览器访问：

```text
http://localhost:5173
```

进入页面后先注册一个本地演示账号，再上传 GeoJSON 轨迹文件。前端会调用后端完成轨迹清洗、停留点识别、聚类和画像生成，并在地图中展示原始轨迹点、清洗后轨迹线、停留点和常驻区域。

如果使用 VS Code 插件预览，后端已经允许常见本地端口：

```text
5173, 5500, 3000, 8080
```

也可以一次启动前后端：

```bash
./启动全部.sh
```

## Vue 3 前端框架版

按照计划书准备的 Vue 3 + Vite + Leaflet + ECharts 版本位于：

```text
前端Vue版/
```

需要先安装 Node.js 和 npm，然后运行：

```bash
cd /home/hongshao/projects/webgis-profile/前端Vue版
npm install
npm run dev
```

访问：

```text
http://localhost:5174
```

之后也可以直接运行：

```bash
./启动Vue前端.sh
```

如果没有系统级 Node，本项目已经支持使用项目内 Node 环境：

```bash
./使用Node环境.sh
```

进入新 shell 后可运行：

```bash
cd 前端Vue版
npm install
npm run dev
```

## 本地开源模型

后端默认调用 Ollama：

```text
http://localhost:11434/api/generate
```

默认模型名在 [backend/app/config.py](/home/hongshao/projects/webgis-profile/backend/app/config.py) 中配置为：

```text
qwen3:4b
```

启动模型示例：

```bash
ollama run qwen3:4b
```

如果 Ollama 没启动，系统会自动返回 fallback 中文报告，不会影响轨迹分析。

## 运行测试

```bash
PYTHONPATH=backend python3 -m pytest backend/tests
```

## 数据库

当前使用 SQLite，数据库文件默认位于：

```text
data/webgis_profile.db
```

空间缓冲区、距离、相交等计算由 `shapely`、`pyproj`、`geopandas` 完成；SQLite 主要保存数据集和分析结果索引。

常用 SQLite 脚本：

```bash
./查看数据库.sh
./查看数据表.sh
./查询表内容.sh datasets 20
./查询表内容.sh analyses 10
./备份数据库.sh
./清空数据库.sh
```
