const API_BASE = "http://8.141.96.238:8000/api";
const USERS_KEY = "webgis_profile_users";
const CURRENT_USER_KEY = "webgis_profile_current_user";

const state = {
  datasetId: null,
  analysisId: null,
  layers: {},
  profile: null,
  currentUser: null,
};

const elements = {
  authView: document.querySelector("#authView"),
  appView: document.querySelector("#appView"),
  authServiceStatus: document.querySelector("#authServiceStatus"),
  serviceStatus: document.querySelector("#serviceStatus"),
  loginTab: document.querySelector("#loginTab"),
  registerTab: document.querySelector("#registerTab"),
  loginForm: document.querySelector("#loginForm"),
  registerForm: document.querySelector("#registerForm"),
  authMessage: document.querySelector("#authMessage"),
  currentUserName: document.querySelector("#currentUserName"),
  logoutButton: document.querySelector("#logoutButton"),
  fileInput: document.querySelector("#fileInput"),
  analyzeButton: document.querySelector("#analyzeButton"),
  reportButton: document.querySelector("#reportButton"),
  chatButton: document.querySelector("#chatButton"),
  exportButton: document.querySelector("#exportButton"),
  fitMapButton: document.querySelector("#fitMapButton"),
  fileName: document.querySelector("#fileName"),
  datasetId: document.querySelector("#datasetId"),
  analysisId: document.querySelector("#analysisId"),
  pointCount: document.querySelector("#pointCount"),
  mapSubtitle: document.querySelector("#mapSubtitle"),
  message: document.querySelector("#message"),
  metrics: document.querySelector("#metrics"),
  labels: document.querySelector("#labels"),
  candidates: document.querySelector("#candidates"),
  poiCategories: document.querySelector("#poiCategories"),
  reportText: document.querySelector("#reportText"),
  chatQuestion: document.querySelector("#chatQuestion"),
  chatAnswer: document.querySelector("#chatAnswer"),
  trajectoryStats: document.querySelector("#trajectoryStats"),
};

const map = L.map("map", {
  zoomControl: true,
  preferCanvas: true,
}).setView([39.908, 116.397], 12);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; OpenStreetMap contributors",
}).addTo(map);

const layerStyles = {
  raw: {
    pointToLayer: (_, latlng) =>
      L.circleMarker(latlng, {
        radius: 4,
        color: "#1f6feb",
        weight: 1,
        fillColor: "#1f6feb",
        fillOpacity: 0.62,
      }),
  },
  cleaned: {
    style: {
      color: "#174ea6",
      weight: 4,
      opacity: 0.82,
    },
  },
  stays: {
    pointToLayer: (feature, latlng) =>
      L.circleMarker(latlng, {
        radius: Math.min(18, Math.max(8, (feature.properties.duration_min || 20) / 7)),
        color: "#d97706",
        weight: 2,
        fillColor: "#f59e0b",
        fillOpacity: 0.56,
      }),
  },
  clusters: {
    pointToLayer: (feature, latlng) => {
      const role = feature.properties.role;
      const color =
        role === "home_candidate"
          ? "#6d45d8"
          : role === "work_or_school_candidate"
            ? "#16815f"
            : "#475569";
      return L.circleMarker(latlng, {
        radius: 13,
        color,
        weight: 3,
        fillColor: color,
        fillOpacity: 0.18,
      });
    },
  },
  poi: {
    style: {
      color: "#0f766e",
      weight: 2,
      opacity: 0.72,
      fillColor: "#14b8a6",
      fillOpacity: 0.14,
    },
    pointToLayer: (_, latlng) =>
      L.circleMarker(latlng, {
        radius: 5,
        color: "#0f766e",
        weight: 1.5,
        fillColor: "#2dd4bf",
        fillOpacity: 0.68,
      }),
  },
};

function getUsers() {
  try {
    return JSON.parse(localStorage.getItem(USERS_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveUsers(users) {
  localStorage.setItem(USERS_KEY, JSON.stringify(users));
}

function setCurrentUser(user) {
  state.currentUser = user;
  if (user) {
    localStorage.setItem(CURRENT_USER_KEY, JSON.stringify(user));
  } else {
    localStorage.removeItem(CURRENT_USER_KEY);
  }
  renderAuthState();
}

function getSavedUser() {
  try {
    return JSON.parse(localStorage.getItem(CURRENT_USER_KEY) || "null");
  } catch {
    return null;
  }
}

function showAuthMessage(text, isError = false) {
  elements.authMessage.textContent = text;
  elements.authMessage.style.color = isError ? "#b42318" : "#667085";
}

function setMessage(text, isError = false) {
  elements.message.textContent = text;
  elements.message.style.color = isError ? "#b42318" : "#667085";
}

function renderAuthState() {
  if (state.currentUser) {
    elements.authView.classList.add("hidden");
    elements.appView.classList.remove("hidden");
    elements.currentUserName.textContent = `${state.currentUser.name}，欢迎使用`;
    setTimeout(() => map.invalidateSize(), 80);
  } else {
    elements.authView.classList.remove("hidden");
    elements.appView.classList.add("hidden");
  }
}

function switchAuthTab(mode) {
  const isLogin = mode === "login";
  elements.loginTab.classList.toggle("active", isLogin);
  elements.registerTab.classList.toggle("active", !isLogin);
  elements.loginForm.classList.toggle("hidden", !isLogin);
  elements.registerForm.classList.toggle("hidden", isLogin);
  showAuthMessage(isLogin ? "请登录后进入轨迹工作台。" : "注册信息会保存在当前浏览器。");
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = await response.json();
      detail = data.detail || detail;
    } catch {
      // Keep the HTTP status text.
    }
    throw new Error(detail);
  }
  return response.json();
}

async function checkService() {
  try {
    const data = await requestJson(`${API_BASE}/health`);
    const text = `后端已连接 v${data.version}`;
    elements.serviceStatus.textContent = text;
    elements.authServiceStatus.textContent = text;
  } catch {
    elements.serviceStatus.textContent = "后端未连接";
    elements.authServiceStatus.textContent = "后端未连接";
  }
}

function translateKey(key) {
  const names = {
    point_id: "点编号",
    user_id: "用户",
    track_id: "轨迹",
    timestamp: "时间",
    arrive_ts: "到达",
    leave_ts: "离开",
    duration_min: "停留分钟",
    point_count: "点数",
    cluster_id: "聚类",
    role: "角色",
    visit_count: "访问次数",
    total_duration_min: "累计分钟",
    night_duration_min: "夜间分钟",
    weekday_day_duration_min: "工作日白天分钟",
    distance_m: "距离米",
    speed_kmh: "速度",
    poi_id: "兴趣点编号",
    name: "名称",
    category: "OSM 类型",
    category_group: "语义分类",
    osm_type: "OSM 对象",
    geometry_type: "几何类型",
    is_area: "是否面要素",
    area_m2: "面积平方米",
    tags: "OSM 标签",
  };
  return names[key] || key;
}

function translateValue(value) {
  const roles = {
    home_candidate: "夜间高频停留区域",
    work_or_school_candidate: "工作/学习候选区域",
    unknown: "未识别",
    true: "是",
    false: "否",
    node: "点",
    way: "道路/面",
    relation: "关系面",
    Point: "点",
    LineString: "线",
    Polygon: "面",
  };
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (value && typeof value === "object") {
    const entries = Object.entries(value).slice(0, 6);
    return entries.map(([key, item]) => `${key}=${item}`).join("，") || "-";
  }
  return roles[value] || (value ?? "-");
}

function popupContent(feature) {
  const props = feature.properties || {};
  const rows = Object.entries(props)
    .slice(0, 10)
    .map(([key, value]) => `<strong>${translateKey(key)}</strong>: ${translateValue(value)}`)
    .join("<br />");
  return rows || "无属性";
}

function clearMapLayers() {
  Object.values(state.layers).forEach((layer) => map.removeLayer(layer));
  state.layers = {};
}

function addGeoJsonLayer(name, geojson) {
  const options = {
    ...(layerStyles[name] || {}),
    onEachFeature: (feature, layer) => {
      layer.bindPopup(popupContent(feature));
    },
  };
  const layer = L.geoJSON(geojson, options);
  state.layers[name] = layer;
  const checkbox = document.querySelector(`[data-layer="${name}"]`);
  if (!checkbox || checkbox.checked) {
    layer.addTo(map);
  }
  return layer;
}

function visibleLayers() {
  return Object.values(state.layers).filter((layer) => map.hasLayer(layer));
}

function fitToVisibleLayers() {
  const group = L.featureGroup(visibleLayers());
  if (group.getLayers().length > 0) {
    map.fitBounds(group.getBounds(), { padding: [26, 26], maxZoom: 16 });
  }
}

function metricCard(label, value) {
  const card = document.createElement("div");
  card.className = "metric";
  card.innerHTML = `<strong>${value ?? "-"}</strong><span>${label}</span>`;
  return card;
}

function renderProfile(profile) {
  const metrics = profile.metrics || {};
  elements.metrics.replaceChildren(
    metricCard("活动半径 km", metrics.activity_radius_km),
    metricCard("日均出行 km", metrics.daily_distance_km_mean),
    metricCard("规律性评分", metrics.regularity_score),
    metricCard("停留点数量", metrics.stay_point_count),
    metricCard("常驻区域数", metrics.cluster_count),
    metricCard("通勤距离 km", metrics.commute_distance_km),
  );

  const labels = profile.labels || [];
  if (labels.length === 0) {
    elements.labels.innerHTML = '<p class="reportText">暂无稳定画像标签</p>';
  } else {
    elements.labels.replaceChildren(
      ...labels.map((item) => {
        const node = document.createElement("div");
        node.className = "labelItem";
        node.innerHTML = `
          <strong>${item.name}</strong>
          <p>${(item.evidence || []).join("；")}</p>
        `;
        return node;
      }),
    );
  }

  renderCandidates(profile.candidates || {});
  renderPoiCategories(profile.top_poi_categories || []);
}

function renderCandidates(candidates) {
  const rows = [
    ["夜间高频停留区域", candidates.home_candidate],
    ["工作/学习候选区域", candidates.work_or_school_candidate],
  ].filter(([, value]) => value);

  if (rows.length === 0) {
    elements.candidates.innerHTML = '<p class="reportText">暂无候选活动区域</p>';
    return;
  }

  elements.candidates.replaceChildren(
    ...rows.map(([title, item]) => {
      const node = document.createElement("div");
      node.className = "candidateItem";
      node.innerHTML = `
        <strong>${title}</strong>
        <p>访问 ${item.visit_count} 次，累计停留 ${item.total_duration_min} 分钟；坐标 ${Number(item.lon).toFixed(5)}, ${Number(item.lat).toFixed(5)}</p>
      `;
      return node;
    }),
  );
}

function renderPoiCategories(categories) {
  if (categories.length === 0) {
    elements.poiCategories.innerHTML = '<p class="reportText">尚未启用或未匹配到兴趣点</p>';
    return;
  }
  elements.poiCategories.replaceChildren(
    ...categories.map((item) => {
      const node = document.createElement("div");
      node.className = "candidateItem";
      const names = item.top_names?.length ? `代表地点：${item.top_names.join("、")}` : "暂无具体名称";
      node.innerHTML = `
        <strong>${item.category_group || "未分类兴趣点"} · ${item.category}</strong>
        <p>按停留时长加权 ${item.weighted_duration_min} 分钟；${names}</p>
      `;
      return node;
    }),
  );
}

function featureTimeRange(rawGeojson) {
  const times = (rawGeojson.features || [])
    .map((feature) => feature.properties?.timestamp)
    .filter(Boolean)
    .sort();
  if (times.length === 0) {
    return "-";
  }
  const start = times[0].slice(0, 16).replace("T", " ");
  const end = times[times.length - 1].slice(0, 16).replace("T", " ");
  return `${start} 至 ${end}`;
}

function renderTrajectoryStats(summary, rawGeojson) {
  const timeRange = featureTimeRange(rawGeojson);
  elements.trajectoryStats.innerHTML = `
    <div><strong>${summary.cleaned_point_count || 0}</strong><span>清洗点数</span></div>
    <div><strong>${summary.stay_point_count || 0}</strong><span>停留点</span></div>
    <div><strong>${summary.cluster_count || 0}</strong><span>常驻区域</span></div>
    <div><strong>${timeRange}</strong><span>时间范围</span></div>
  `;
}

function getAnalyzePayload() {
  return {
    stay_distance_m: Number(document.querySelector("#stayDistance").value),
    stay_time_min: Number(document.querySelector("#stayTime").value),
    cluster_eps_m: Number(document.querySelector("#clusterEps").value),
    cluster_min_samples: Number(document.querySelector("#clusterMinSamples").value),
    poi_radius_m: Number(document.querySelector("#poiRadius").value),
    enable_osm_poi: document.querySelector("#enableOsmPoi").checked,
    enable_llm_report: false,
  };
}

async function uploadSelectedFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  setMessage("正在上传轨迹文件");
  const data = await requestJson(`${API_BASE}/upload/geojson`, {
    method: "POST",
    body: formData,
  });
  state.datasetId = data.dataset_id;
  state.analysisId = null;
  elements.fileName.textContent = file.name;
  elements.datasetId.textContent = data.dataset_id;
  elements.analysisId.textContent = "-";
  elements.pointCount.textContent = data.point_count;
  elements.analyzeButton.disabled = false;
  elements.reportButton.disabled = true;
  elements.chatButton.disabled = true;
  elements.exportButton.disabled = true;
  elements.reportText.textContent = "-";
  elements.chatAnswer.textContent = "-";
  elements.mapSubtitle.textContent = `已上传 ${data.point_count} 个轨迹点`;
  clearMapLayers();
  setMessage(data.warnings?.length ? `上传完成，存在 ${data.warnings.length} 条提示` : "轨迹文件上传完成");
}

async function runAnalysis() {
  if (!state.datasetId) {
    return;
  }
  setMessage("正在分析手机轨迹");
  elements.analyzeButton.disabled = true;
  const analysis = await requestJson(`${API_BASE}/analyze/${state.datasetId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(getAnalyzePayload()),
  });
  state.analysisId = analysis.analysis_id;
  elements.analysisId.textContent = analysis.analysis_id;

  clearMapLayers();
  const layerNames = ["raw", "cleaned", "stays", "clusters", "poi"];
  const layerResponses = await Promise.all(
    layerNames.map((name) =>
      requestJson(`${API_BASE}/layers/${analysis.analysis_id}/${name}`)
        .then((geojson) => [name, geojson])
        .catch(() => [name, null]),
    ),
  );

  let rawGeojson = null;
  layerResponses.forEach(([name, geojson]) => {
    if (geojson) {
      if (name === "raw") {
        rawGeojson = geojson;
      }
      addGeoJsonLayer(name, geojson);
    }
  });
  fitToVisibleLayers();

  state.profile = await requestJson(`${API_BASE}/profile/${analysis.analysis_id}`);
  renderProfile(state.profile);
  renderTrajectoryStats(analysis.summary, rawGeojson || { features: [] });
  elements.reportButton.disabled = false;
  elements.chatButton.disabled = false;
  elements.exportButton.disabled = false;
  elements.analyzeButton.disabled = false;
  elements.mapSubtitle.textContent = `分析编号 ${analysis.analysis_id}`;
  setMessage(
    `分析完成：识别 ${analysis.summary.stay_point_count} 个停留点，${analysis.summary.cluster_count} 个常驻区域`,
  );
}

async function generateReport() {
  if (!state.analysisId) {
    return;
  }
  setMessage("正在生成画像报告");
  elements.reportButton.disabled = true;
  const data = await requestJson(`${API_BASE}/profile/${state.analysisId}/report`, {
    method: "POST",
  });
  elements.reportText.textContent = data.report_text;
  elements.reportButton.disabled = false;
  setMessage("画像报告已生成");
}

async function askProfileQuestion() {
  if (!state.analysisId) {
    return;
  }
  const question = elements.chatQuestion.value.trim();
  if (!question) {
    setMessage("请先输入问题", true);
    return;
  }
  setMessage("正在调用画像助手");
  elements.chatButton.disabled = true;
  const data = await requestJson(`${API_BASE}/chat/${state.analysisId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const refs = data.evidence_refs?.length
    ? `\n\n证据：\n${data.evidence_refs.map((item) => `- ${item}`).join("\n")}`
    : "";
  elements.chatAnswer.textContent = `${data.answer}${refs}`;
  elements.chatButton.disabled = false;
  setMessage("画像问答已完成");
}

function exportAnalysis() {
  if (!state.analysisId) {
    return;
  }
  window.open(`${API_BASE}/export/${state.analysisId}`, "_blank");
}

elements.loginTab.addEventListener("click", () => switchAuthTab("login"));
elements.registerTab.addEventListener("click", () => switchAuthTab("register"));

elements.registerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const name = document.querySelector("#registerName").value.trim();
  const phone = document.querySelector("#registerPhone").value.trim();
  const password = document.querySelector("#registerPassword").value;
  const confirm = document.querySelector("#registerPasswordConfirm").value;
  if (!name || !phone || !password) {
    showAuthMessage("请完整填写注册信息。", true);
    return;
  }
  if (password !== confirm) {
    showAuthMessage("两次输入的密码不一致。", true);
    return;
  }
  const users = getUsers();
  if (users.some((user) => user.phone === phone)) {
    showAuthMessage("该手机号已经注册。", true);
    return;
  }
  users.push({ name, phone, password });
  saveUsers(users);
  setCurrentUser({ name, phone });
  showAuthMessage("注册成功。");
});

elements.loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const phone = document.querySelector("#loginPhone").value.trim();
  const password = document.querySelector("#loginPassword").value;
  const user = getUsers().find((item) => item.phone === phone && item.password === password);
  if (!user) {
    showAuthMessage("手机号或密码不正确。", true);
    return;
  }
  setCurrentUser({ name: user.name, phone: user.phone });
});

elements.logoutButton.addEventListener("click", () => {
  setCurrentUser(null);
});

elements.fileInput.addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) {
    return;
  }
  try {
    await uploadSelectedFile(file);
  } catch (error) {
    setMessage(`上传失败：${error.message}`, true);
  }
});

elements.analyzeButton.addEventListener("click", async () => {
  try {
    await runAnalysis();
  } catch (error) {
    elements.analyzeButton.disabled = false;
    setMessage(`分析失败：${error.message}`, true);
  }
});

elements.reportButton.addEventListener("click", async () => {
  try {
    await generateReport();
  } catch (error) {
    elements.reportButton.disabled = false;
    setMessage(`报告失败：${error.message}`, true);
  }
});

elements.chatButton.addEventListener("click", async () => {
  try {
    await askProfileQuestion();
  } catch (error) {
    elements.chatButton.disabled = false;
    setMessage(`问答失败：${error.message}`, true);
  }
});

elements.exportButton.addEventListener("click", exportAnalysis);

elements.fitMapButton.addEventListener("click", fitToVisibleLayers);

document.querySelectorAll("[data-layer]").forEach((checkbox) => {
  checkbox.addEventListener("change", (event) => {
    const name = event.target.dataset.layer;
    const layer = state.layers[name];
    if (!layer) {
      return;
    }
    if (event.target.checked) {
      layer.addTo(map);
    } else {
      map.removeLayer(layer);
    }
  });
});

state.currentUser = getSavedUser();
renderAuthState();
checkService();
