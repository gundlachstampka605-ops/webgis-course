<template>
  <section v-if="!currentUser" class="authView">
    <div class="authPanel">
      <div class="authBrand">
        <p>WebGIS 轨迹画像平台</p>
        <h1>手机轨迹个人画像系统</h1>
        <p class="authLead">
          上传 GeoJSON 轨迹后，自动完成轨迹清洗、停留识别、停留聚类判断、POI 名称匹配和本地模型画像报告。
        </p>
        <div class="authHighlights">
          <span>OSM 在线底图</span>
          <span>POI 名称识别</span>
          <span>建筑面要素</span>
        </div>
        <span>{{ serviceText }}</span>
      </div>
      <form class="authCard" @submit.prevent="submitAuth">
        <div class="authTabs">
          <button type="button" :class="{ active: mode === 'login' }" @click="mode = 'login'">登录</button>
          <button type="button" :class="{ active: mode === 'register' }" @click="mode = 'register'">注册</button>
        </div>
        <label v-if="mode === 'register'">
          姓名
          <input v-model.trim="auth.name" placeholder="例如：张三" required />
        </label>
        <label>
          用户类型
          <select v-model="auth.role">
            <option value="user">普通用户</option>
            <option value="admin">管理员</option>
          </select>
        </label>
        <label>
          手机号
          <input v-model.trim="auth.phone" placeholder="请输入手机号" required />
        </label>
        <label>
          密码
          <input v-model="auth.password" type="password" placeholder="请输入密码" required />
        </label>
        <label v-if="auth.role === 'admin'">
          管理员验证
          <span class="challengeQuestion">{{ adminChallengeQuestion }}</span>
          <input v-model.trim="auth.challengeAnswer" placeholder="请输入答案" required />
        </label>
        <button class="primaryButton" type="submit">{{ mode === "login" ? "进入系统" : "创建账号" }}</button>
        <p>{{ authMessage }}</p>
      </form>
    </div>
  </section>

  <section v-else class="appView">
    <header class="topbar">
      <div>
        <h1>手机轨迹可视化与个人画像</h1>
        <p>{{ serviceText }} / 本地分析工作台</p>
      </div>
      <div class="userBar">
        <span>{{ currentUser.name }}，欢迎使用</span>
        <button @click="logout">退出</button>
      </div>
    </header>

    <main class="layout" :style="layoutStyle">
      <aside class="panel leftPanel">
        <h2>轨迹数据</h2>
        <div class="dataTools">
          <div class="filePicker customFilePicker">
            <button type="button" @click="fileInput?.click()">选择文件</button>
            <span>{{ filePickerText }}</span>
            <input
              ref="fileInput"
              type="file"
              accept=".geojson,.json,.gpx,application/json,application/gpx+xml"
              @change="uploadFile"
            />
          </div>
          <div class="dataToolGrid">
            <button type="button" @click="openDatasetDialog">选择历史轨迹</button>
            <button type="button" @click="openStacBrowser">标准数据目录</button>
          </div>
          <button class="primaryButton analyzeButton" :disabled="!datasetId || loading" @click="runAnalysis">开始轨迹分析</button>
        </div>

        <dl>
          <div><dt>文件</dt><dd>{{ fileName || "未选择" }}</dd></div>
          <div><dt>数据集</dt><dd>{{ datasetId || "-" }}</dd></div>
          <div><dt>分析编号</dt><dd>{{ analysisId || "-" }}</dd></div>
          <div><dt>轨迹点</dt><dd>{{ pointCount }}</dd></div>
        </dl>

        <details class="controlGroup" open>
          <summary>
            <span>分析参数</span>
            <small>停留 {{ params.stay_distance_m }}m / {{ params.stay_time_min }}min</small>
          </summary>
          <div class="compactFields">
            <label>停留距离 m<input v-model.number="params.stay_distance_m" type="number" min="1" /></label>
            <label>停留时间 min<input v-model.number="params.stay_time_min" type="number" min="1" /></label>
            <label>聚类半径 m<input v-model.number="params.cluster_eps_m" type="number" min="1" /></label>
            <label>最小样本<input v-model.number="params.cluster_min_samples" type="number" min="1" /></label>
            <label>常驻访问<input v-model.number="params.routine_min_visits" type="number" min="1" /></label>
            <label>常驻停留 min<input v-model.number="params.routine_min_duration_min" type="number" min="1" /></label>
            <label>兴趣点半径 m<input v-model.number="params.poi_radius_m" type="number" min="1" /></label>
          </div>
          <label class="row compactToggle">
            <input v-model="params.enable_osm_poi" type="checkbox" />
            启用 OSM 兴趣点语义
          </label>
        </details>

        <details class="controlGroup" open>
          <summary>
            <span>图层</span>
            <small>{{ visibleLayerCount }} / {{ layerOptions.length }} 已显示</small>
          </summary>
          <div class="layerToggleGrid">
            <label v-for="item in layerOptions" :key="item.name" class="row layerToggle">
              <input v-model="item.visible" type="checkbox" @change="toggleLayer(item.name)" />
              {{ item.label }}
            </label>
          </div>
        </details>
      </aside>

      <div class="resizer leftResizer" @pointerdown="startResize('left', $event)"></div>

      <section class="mapArea">
        <div class="mapHeader">
          <strong>轨迹地图</strong>
          <button @click="fitMap">定位轨迹范围</button>
        </div>
        <div class="mapWrap">
          <div id="map"></div>
          <div class="mapLegend">
            <span><i class="legendDot rawDot"></i>原始点</span>
            <span><i class="legendLine trackLine"></i>轨迹线</span>
            <span><i class="legendDot startDot"></i>起点</span>
            <span><i class="legendDot endDot"></i>终点</span>
            <span><i class="legendDot stayDot"></i>停留点</span>
            <span><i class="legendDot clusterDot"></i>停留聚类</span>
            <span><i class="legendDot routineDot"></i>常驻候选点</span>
            <span><i class="legendDot poiDot"></i>POI/建筑面</span>
          </div>
        </div>
      </section>

      <div class="resizer rightResizer" @pointerdown="startResize('right', $event)"></div>

      <aside class="panel rightPanel">
        <h2>分析结果</h2>
        <div class="actionStack">
          <button type="button" :disabled="!profile" @click="profileDialogOpen = true">查看人物画像</button>
          <button type="button" :disabled="!profile" @click="openChartDialog">查看统计图表</button>
          <button class="primaryButton" type="button" :disabled="!analysisId || loading" @click="openReportDialog">
            生成/查看画像报告
          </button>
          <button type="button" :disabled="!analysisId || loading" @click="chatDialogOpen = true">
            打开连续问答
          </button>
          <button type="button" :disabled="!analysisId" @click="openAnalysisStac">
            查看分析目录
          </button>
        </div>
      </aside>
    </main>

    <div v-if="profileDialogOpen" class="modalBackdrop" @click.self="profileDialogOpen = false">
      <section class="datasetDialog wideDialog" role="dialog" aria-modal="true" aria-labelledby="profileTitle">
        <header class="dialogHeader">
          <div>
            <h2 id="profileTitle">人物画像</h2>
            <p>结构化指标、画像标签和 POI 语义证据。</p>
          </div>
          <button type="button" @click="profileDialogOpen = false">关闭</button>
        </header>
        <div class="dialogBody">
          <h2>画像指标</h2>
          <div class="metricGrid">
            <div v-for="item in metricCards" :key="item.label" class="metric">
              <strong>{{ item.value ?? "-" }}</strong>
              <span>{{ item.label }}</span>
            </div>
          </div>

          <h2>运动状态</h2>
          <article class="infoItem motionItem">
            <strong>{{ profile?.motion_state?.dominant_motion_state || "速度证据不足" }}</strong>
            <p>{{ (profile?.motion_state?.evidence || []).join("；") }}</p>
            <div class="motionBars">
              <span
                v-for="item in speedBucketCards"
                :key="item.label"
                :style="{ '--ratio': item.value }"
              >
                <i></i>
                {{ item.label }} {{ Math.round(item.value * 100) }}%
              </span>
            </div>
          </article>

          <h2>画像标签</h2>
          <article v-for="label in profile?.labels || []" :key="label.name" class="infoItem">
            <strong>{{ label.name }}</strong>
            <p>{{ (label.evidence || []).join("；") }}</p>
          </article>
          <p v-if="!profile?.labels?.length" class="emptyText">暂无稳定画像标签。</p>

          <h2>兴趣点偏好</h2>
          <article v-for="item in profile?.top_poi_categories || []" :key="item.category" class="infoItem poiItem">
            <strong>{{ item.category_group || "未分类兴趣点" }} · {{ item.category }}</strong>
            <p>
              加权停留 {{ item.weighted_duration_min }} 分钟；
              {{ item.top_names?.length ? `代表地点：${item.top_names.join("、")}` : "暂无具体名称" }}
            </p>
          </article>
          <article v-if="profile?.top_poi_categories?.length === 0 && profile?.poi_context?.top_pois?.length" class="infoItem poiItem">
            <strong>轨迹附近地点参考</strong>
            <p>
              {{ profile.poi_context.top_pois.slice(0, 8).map((item) => `${item.name}（${item.category_group || item.category}）`).join("、") }}
            </p>
          </article>
        </div>
      </section>
    </div>

    <div v-if="chartDialogOpen" class="modalBackdrop" @click.self="chartDialogOpen = false">
      <section class="datasetDialog wideDialog" role="dialog" aria-modal="true" aria-labelledby="chartTitle">
        <header class="dialogHeader">
          <div>
            <h2 id="chartTitle">统计图表</h2>
            <p>画像指标雷达图和兴趣点偏好分布。</p>
          </div>
          <button type="button" @click="chartDialogOpen = false">关闭</button>
        </header>
        <div class="dialogBody">
          <div class="chartRow modalChartRow">
            <div ref="metricChart" class="chart"></div>
            <div ref="poiChart" class="chart"></div>
          </div>
        </div>
      </section>
    </div>

    <div v-if="reportDialogOpen" class="modalBackdrop" @click.self="reportDialogOpen = false">
      <section class="datasetDialog wideDialog" role="dialog" aria-modal="true" aria-labelledby="reportTitle">
        <header class="dialogHeader">
          <div>
            <h2 id="reportTitle">画像报告</h2>
            <p>由本地模型结合结构化画像和 POI 证据生成。</p>
          </div>
          <button type="button" @click="reportDialogOpen = false">关闭</button>
        </header>
        <div class="dialogBody">
          <div class="modelBox">
            <label>
              大模型来源
              <select v-model="modelProvider" @change="saveModelProvider">
                <option value="ollama">本地 Ollama</option>
                <option value="ark">豆包 API</option>
                <option value="auto">自动选择</option>
              </select>
            </label>
            <div class="quotaBox">
              <div>
                <strong>豆包 API 本地预算</strong>
                <span>{{ budgetText }}</span>
              </div>
              <i><b :style="{ width: budgetProgressWidth }"></b></i>
              <small>{{ llmStatus?.ark_budget?.note || "按 token usage 估算，并非账户真实余额。" }}</small>
            </div>
          </div>
          <button class="primaryButton" :disabled="!analysisId || loading" @click="generateReport">重新生成报告</button>
          <pre class="reportText modalText">{{ reportText }}</pre>
        </div>
      </section>
    </div>

    <div v-if="chatDialogOpen" class="modalBackdrop" @click.self="chatDialogOpen = false">
      <section class="datasetDialog wideDialog" role="dialog" aria-modal="true" aria-labelledby="chatTitle">
        <header class="dialogHeader">
          <div>
            <h2 id="chatTitle">连续证据问答</h2>
            <p>会保留当前弹窗内的上下文，支持继续追问更详细画像。</p>
          </div>
          <button type="button" @click="chatDialogOpen = false">关闭</button>
        </header>
        <div class="dialogBody chatDialogBody">
          <div class="modelBox compactModelBox">
            <label>
              大模型来源
              <select v-model="modelProvider" @change="saveModelProvider">
                <option value="ollama">本地 Ollama</option>
                <option value="ark">豆包 API</option>
                <option value="auto">自动选择</option>
              </select>
            </label>
            <div class="quotaBox">
              <div>
                <strong>豆包 API 本地预算</strong>
                <span>{{ budgetText }}</span>
              </div>
              <i><b :style="{ width: budgetProgressWidth }"></b></i>
            </div>
          </div>
          <div class="chatHistory">
            <article v-for="(item, index) in chatHistory" :key="index" :class="['chatBubble', item.role]">
              <strong>{{ item.role === 'user' ? '你' : '画像助手' }}</strong>
              <div v-if="item.pending" class="typingDots" aria-label="画像助手正在思考">
                <span></span>
                <span></span>
                <span></span>
              </div>
              <p v-else>{{ item.content }}</p>
            </article>
            <p v-if="chatHistory.length === 0" class="emptyText">可以询问“这个人的活动范围更像校园生活还是通勤出行？”之类的问题。</p>
          </div>
          <form class="chatForm" @submit.prevent="askQuestion">
            <input v-model="question" placeholder="继续追问画像细节" />
            <button class="primaryButton" :disabled="!analysisId || loading || chatPending" type="submit">发送</button>
          </form>
        </div>
      </section>
    </div>

    <div v-if="historyDialogOpen" class="modalBackdrop" @click.self="closeDatasetDialog">
      <section class="datasetDialog" role="dialog" aria-modal="true" aria-labelledby="historyTitle">
        <header class="dialogHeader">
          <div>
            <h2 id="historyTitle">选择历史轨迹</h2>
            <p>从已经上传过的数据中继续分析，避免重复上传同一份文件。</p>
          </div>
          <button type="button" @click="closeDatasetDialog">关闭</button>
        </header>
        <div class="datasetList">
          <article
            v-for="item in datasets"
            :key="item.dataset_id"
            class="datasetOption"
          >
            <strong>{{ item.filename }}</strong>
            <span>{{ item.point_count }} 个轨迹点 / {{ item.user_count }} 个用户 / {{ formatDate(item.created_at) }}</span>
            <small>{{ item.dataset_id }}</small>
            <div class="datasetActions">
              <button type="button" @click="selectExistingDataset(item.dataset_id)">选择</button>
              <button type="button" @click="openDatasetStac(item.dataset_id)">数据目录</button>
              <button
                v-if="item.latest_analysis_id"
                type="button"
                @click="openAnalysisStac(item.latest_analysis_id)"
              >
                分析目录
              </button>
            </div>
          </article>
          <p v-if="datasets.length === 0" class="emptyText">暂无历史数据。</p>
        </div>
      </section>
    </div>

    <div v-if="stacDialogOpen" class="modalBackdrop" @click.self="stacDialogOpen = false">
      <section class="datasetDialog stacDialog" role="dialog" aria-modal="true" aria-labelledby="stacTitle">
        <header class="dialogHeader">
          <div>
            <h2 id="stacTitle">标准数据目录</h2>
            <p>按数据集合、时间、空间范围或关键词检索轨迹数据与分析资产。</p>
          </div>
          <button type="button" @click="stacDialogOpen = false">关闭</button>
        </header>
        <div class="stacBrowser">
          <form class="stacSearchForm" @submit.prevent="searchStac">
            <label>
              集合
              <select v-model="stacFilters.collection">
                <option value="all">全部</option>
                <option value="datasets">上传数据</option>
                <option value="analyses">分析结果</option>
              </select>
            </label>
            <label>
              关键词
              <input v-model="stacFilters.query" placeholder="文件名或数据编号" />
            </label>
            <label>
              开始时间
              <input v-model="stacFilters.start" type="datetime-local" />
            </label>
            <label>
              结束时间
              <input v-model="stacFilters.end" type="datetime-local" />
            </label>
            <label>
              空间范围
              <input v-model="stacFilters.bbox" placeholder="西,南,东,北" />
            </label>
            <button class="primaryButton" :disabled="stacLoading" type="submit">搜索</button>
          </form>

          <div class="stacResults">
            <article
              v-for="item in stacResults"
              :key="`${item.collection}-${item.id}`"
              :class="['stacResult', { active: selectedStacItem?.id === item.id }]"
              @click="selectedStacItem = item"
            >
              <div>
                <strong>{{ item.id }}</strong>
                <span>{{ stacCollectionLabel(item.collection) }} / {{ stacTimeLabel(item) }}</span>
              </div>
              <small>{{ stacBboxLabel(item.bbox) }}</small>
            </article>
            <p v-if="!stacLoading && stacResults.length === 0" class="emptyText">暂无匹配的数据项。</p>
            <p v-if="stacLoading" class="emptyText">正在检索标准数据目录...</p>
          </div>

          <aside class="stacDetail">
            <template v-if="selectedStacItem">
              <header>
                <strong>{{ selectedStacItem.id }}</strong>
                <span>{{ stacCollectionLabel(selectedStacItem.collection) }}</span>
              </header>
              <dl>
                <div><dt>时间</dt><dd>{{ stacTimeLabel(selectedStacItem) }}</dd></div>
                <div><dt>范围</dt><dd>{{ stacBboxLabel(selectedStacItem.bbox) }}</dd></div>
                <div><dt>资源</dt><dd>{{ Object.keys(selectedStacItem.assets || {}).length }} 个</dd></div>
              </dl>
              <div class="assetList">
                <button
                  v-for="[name, asset] in stacAssetEntries(selectedStacItem)"
                  :key="name"
                  type="button"
                  @click="openAsset(asset.href)"
                >
                  <strong>{{ stacAssetLabel(name) }}</strong>
                  <span>{{ stacAssetDescription(name, asset) }}</span>
                </button>
              </div>
              <div class="stacSummary">
                <strong>属性摘要</strong>
                <p>{{ stacPropertySummary(selectedStacItem) }}</p>
              </div>
            </template>
            <p v-else class="emptyText">选择一条结果查看资产链接和属性。</p>
          </aside>
        </div>
      </section>
    </div>

    <footer :class="{ messageHidden: !messageVisible }">{{ message }}</footer>
  </section>
</template>

<script setup>
import * as echarts from "echarts";
import L from "leaflet";
import { computed, nextTick, onMounted, reactive, ref } from "vue";

const API_BASE = "http://8.141.96.238:8000/api";
const AUTH_TOKEN_KEY = "webgis_profile_token";
const CURRENT_USER_KEY = "webgis_profile_current_user";

const mode = ref("login");
const auth = reactive({ name: "", phone: "", password: "", role: "user", challengeAnswer: "" });
const authMessage = ref("请登录，或先注册一个本地账号。");
const currentUser = ref(JSON.parse(localStorage.getItem(CURRENT_USER_KEY) || "null"));
const authToken = ref(localStorage.getItem(AUTH_TOKEN_KEY) || "");
const adminChallengeQuestion = ref("请输入管理员验证答案");
const serviceText = ref("后端状态检测中");
const loading = ref(false);
const fileInput = ref(null);
const fileName = ref("");
const fileSource = ref("");
const datasetId = ref("");
const analysisId = ref("");
const pointCount = ref(0);
const datasets = ref([]);
const historyDialogOpen = ref(false);
const stacDialogOpen = ref(false);
const profileDialogOpen = ref(false);
const chartDialogOpen = ref(false);
const reportDialogOpen = ref(false);
const chatDialogOpen = ref(false);
const profile = ref(null);
const reportText = ref("-");
const chatAnswer = ref("-");
const chatHistory = ref([]);
const chatPending = ref(false);
const question = ref("这个用户的出行规律怎么样？");
const modelProvider = ref(localStorage.getItem("webgis_llm_provider") || "ollama");
const llmStatus = ref(null);
const message = ref("等待上传 GeoJSON 轨迹文件");
const messageVisible = ref(true);
const metricChart = ref(null);
const poiChart = ref(null);
const leftPanelWidth = ref(Number(localStorage.getItem("webgis_left_panel_width") || 300));
const rightPanelWidth = ref(Number(localStorage.getItem("webgis_right_panel_width") || 360));
const stacLoading = ref(false);
const stacResults = ref([]);
const selectedStacItem = ref(null);
let map;
let messageTimer;
const mapLayers = {};
const layerData = {};

const layoutStyle = computed(() => ({
  "--left-width": `${leftPanelWidth.value}px`,
  "--right-width": `${rightPanelWidth.value}px`,
}));

const filePickerText = computed(() => {
  if (!fileName.value) return "未选择文件";
  return fileSource.value === "history" ? `历史轨迹：${fileName.value}` : fileName.value;
});

const visibleLayerCount = computed(() => layerOptions.filter((item) => item.visible).length);

const params = reactive({
  stay_distance_m: 200,
  stay_time_min: 20,
  cluster_eps_m: 300,
  cluster_min_samples: 2,
  routine_min_visits: 2,
  routine_min_duration_min: 60,
  poi_radius_m: 200,
  enable_osm_poi: true,
  enable_llm_report: false,
});

const layerOptions = reactive([
  { name: "raw", label: "原始轨迹点", visible: true },
  { name: "cleaned", label: "清洗后轨迹线", visible: true },
  { name: "stays", label: "停留点", visible: true },
  { name: "clusters", label: "停留聚类", visible: true },
  { name: "routine", label: "常驻候选点", visible: true },
  { name: "poi", label: "兴趣点语义", visible: true },
]);

const stacFilters = reactive({
  collection: "all",
  query: "",
  start: "",
  end: "",
  bbox: "",
});

const metricCards = computed(() => {
  const metrics = profile.value?.metrics || {};
  return [
    { label: "活动半径 km", value: metrics.activity_radius_km },
    { label: "日均出行 km", value: metrics.daily_distance_km_mean },
    { label: "平均速度 km/h", value: metrics.avg_speed_kmh },
    { label: "P85速度 km/h", value: metrics.p85_speed_kmh },
    { label: "规律性评分", value: metrics.regularity_score },
    { label: "停留点数量", value: metrics.stay_point_count },
    { label: "停留聚类数", value: metrics.cluster_count },
    { label: "常驻候选区", value: metrics.routine_area_count },
    { label: "通勤距离 km", value: metrics.commute_distance_km },
  ];
});

const speedBucketCards = computed(() => {
  const ratios = profile.value?.motion_state?.speed_bucket_ratios || {};
  return [
    { label: "低速/漂移", value: ratios.stationary_or_drift || 0 },
    { label: "步行", value: ratios.walking || 0 },
    { label: "跑步/慢跑", value: ratios.running_or_jogging || 0 },
    { label: "骑行/电动车", value: ratios.cycling_or_ebike || 0 },
    { label: "机动车/公交", value: ratios.vehicle || 0 },
  ];
});

const budgetText = computed(() => {
  const budget = llmStatus.value?.ark_budget;
  if (!budget) return "正在读取";
  if (!llmStatus.value?.providers?.ark?.api_key_configured) return "未配置 API Key";
  return `已用 ${budget.estimated_used_cny} 元 / 剩余 ${budget.estimated_remaining_cny} 元`;
});

const budgetProgressWidth = computed(() => {
  const ratio = llmStatus.value?.ark_budget?.used_ratio || 0;
  return `${Math.min(100, Math.round(ratio * 100))}%`;
});

async function submitAuth() {
  authMessage.value = "正在验证账号...";
  try {
    const data = await requestJson(`${API_BASE}/auth/${mode.value === "login" ? "login" : "register"}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      skipAuth: true,
      body: JSON.stringify({
        name: auth.name,
        phone: auth.phone,
        password: auth.password,
        role: auth.role,
        challenge_answer: auth.role === "admin" ? auth.challengeAnswer : null,
      }),
    });
    authToken.value = data.token;
    currentUser.value = data.user;
    localStorage.setItem(AUTH_TOKEN_KEY, data.token);
    localStorage.setItem(CURRENT_USER_KEY, JSON.stringify(data.user));
    authMessage.value = "登录成功。";
    nextTick(initMap);
    loadLlmStatus();
  } catch (error) {
    authMessage.value = error.message;
  }
}

function logout() {
  requestJson(`${API_BASE}/auth/logout`, { method: "POST" }).catch(() => {});
  currentUser.value = null;
  authToken.value = "";
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(CURRENT_USER_KEY);
}

function showMessage(text) {
  message.value = text;
  messageVisible.value = true;
  window.clearTimeout(messageTimer);
  messageTimer = window.setTimeout(() => {
    messageVisible.value = false;
  }, 2000);
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function refreshMapSize() {
  if (map) {
    requestAnimationFrame(() => map.invalidateSize());
  }
}

function startResize(side, event) {
  event.preventDefault();
  const startX = event.clientX;
  const startWidth = side === "left" ? leftPanelWidth.value : rightPanelWidth.value;
  document.body.classList.add("isResizing");

  function handleMove(moveEvent) {
    const delta = side === "left" ? moveEvent.clientX - startX : startX - moveEvent.clientX;
    const nextWidth = clamp(startWidth + delta, 240, 560);
    if (side === "left") {
      leftPanelWidth.value = nextWidth;
    } else {
      rightPanelWidth.value = nextWidth;
    }
    refreshMapSize();
  }

  function handleUp() {
    document.body.classList.remove("isResizing");
    localStorage.setItem("webgis_left_panel_width", String(leftPanelWidth.value));
    localStorage.setItem("webgis_right_panel_width", String(rightPanelWidth.value));
    window.removeEventListener("pointermove", handleMove);
    window.removeEventListener("pointerup", handleUp);
    refreshMapSize();
  }

  window.addEventListener("pointermove", handleMove);
  window.addEventListener("pointerup", handleUp);
}

async function requestJson(url, options = {}) {
  const { skipAuth = false, ...fetchOptions } = options;
  const headers = new Headers(options.headers || {});
  if (!skipAuth && authToken.value) {
    headers.set("Authorization", `Bearer ${authToken.value}`);
  }
  const response = await fetch(url, { ...fetchOptions, headers });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (response.status === 401 && !skipAuth) {
      currentUser.value = null;
      authToken.value = "";
      localStorage.removeItem(AUTH_TOKEN_KEY);
      localStorage.removeItem(CURRENT_USER_KEY);
    }
    throw new Error(formatApiError(data.detail, response.statusText));
  }
  return response.json();
}

function formatApiError(detail, fallback) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "";
      if (field === "password" && item.type === "string_too_short") return "密码至少需要 4 个字符";
      if (field === "phone" && item.type === "string_too_short") return "手机号不能为空";
      if (field === "role") return "请选择正确的用户类型";
      return item.msg || JSON.stringify(item);
    });
    return messages.join("；");
  }
  if (detail && typeof detail === "object") {
    return detail.msg || detail.message || JSON.stringify(detail);
  }
  return fallback || "请求失败";
}

async function uploadFile(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  loading.value = true;
  try {
    const data = await requestJson(`${API_BASE}/upload/geojson`, { method: "POST", body: formData });
    fileName.value = file.name;
    fileSource.value = "upload";
    datasetId.value = data.dataset_id;
    pointCount.value = data.point_count;
    await loadDatasets();
    showMessage("轨迹文件上传完成");
  } catch (error) {
    showMessage(`上传失败：${error.message}`);
  } finally {
    loading.value = false;
  }
}

function formatDate(value) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

async function loadDatasets() {
  try {
    const data = await requestJson(`${API_BASE}/upload/datasets`);
    datasets.value = data.datasets || [];
  } catch (error) {
    showMessage(`历史数据读取失败：${error.message}`);
  }
}

async function loadLlmStatus() {
  try {
    llmStatus.value = await requestJson(`${API_BASE}/llm/status`);
  } catch (error) {
    showMessage(`模型状态读取失败：${error.message}`);
  }
}

function saveModelProvider() {
  localStorage.setItem("webgis_llm_provider", modelProvider.value);
}

async function openDatasetDialog() {
  historyDialogOpen.value = true;
  await loadDatasets();
}

function closeDatasetDialog() {
  historyDialogOpen.value = false;
}

function openExternalJson(path) {
  const separator = path.includes("?") ? "&" : "?";
  const tokenPart = authToken.value ? `${separator}token=${encodeURIComponent(authToken.value)}` : "";
  window.open(`${API_BASE}${path}${tokenPart}`, "_blank", "noopener,noreferrer");
}

function openStacCatalog() {
  openExternalJson("/stac/catalog");
}

function localDateTimeToIso(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString();
}

function stacDatetimeFilter() {
  const start = localDateTimeToIso(stacFilters.start);
  const end = localDateTimeToIso(stacFilters.end);
  if (start || end) return `${start || ".."}/${end || ".."}`;
  return "";
}

function stacBboxFilter() {
  if (!stacFilters.bbox.trim()) return null;
  const values = stacFilters.bbox.split(",").map((item) => Number(item.trim()));
  return values.length === 4 && values.every((item) => Number.isFinite(item)) ? values : null;
}

async function searchStac() {
  stacLoading.value = true;
  try {
    const payload = {
      limit: 100,
      collections: stacFilters.collection === "all" ? ["datasets", "analyses"] : [stacFilters.collection],
    };
    if (stacFilters.query.trim()) payload.q = stacFilters.query.trim();
    const datetime = stacDatetimeFilter();
    if (datetime) payload.datetime = datetime;
    const bbox = stacBboxFilter();
    if (bbox) payload.bbox = bbox;
    const data = await requestJson(`${API_BASE}/stac/search`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    stacResults.value = data.features || [];
    selectedStacItem.value = stacResults.value[0] || null;
    showMessage(`数据目录检索完成：${stacResults.value.length} 条结果`);
  } catch (error) {
    showMessage(`数据目录检索失败：${error.message}`);
  } finally {
    stacLoading.value = false;
  }
}

async function openStacBrowser() {
  stacDialogOpen.value = true;
  if (stacResults.value.length === 0) {
    await searchStac();
  }
}

function openDatasetStac(targetDatasetId) {
  if (!targetDatasetId) return;
  openExternalJson(`/stac/collections/datasets/items/${targetDatasetId}`);
}

function openAnalysisStac(targetAnalysisId = analysisId.value) {
  const selectedAnalysisId = typeof targetAnalysisId === "string" ? targetAnalysisId : analysisId.value;
  if (!selectedAnalysisId) return;
  openExternalJson(`/stac/collections/analyses/items/${selectedAnalysisId}`);
}

function stacCollectionLabel(collection) {
  return collection === "analyses" ? "分析结果" : "上传数据";
}

function stacTimeLabel(item) {
  const props = item?.properties || {};
  const start = props.start_datetime || props.datetime;
  const end = props.end_datetime;
  if (start && end && start !== end) return `${formatDate(start)} - ${formatDate(end)}`;
  return formatDate(start);
}

function stacBboxLabel(bbox) {
  if (!Array.isArray(bbox) || bbox.length !== 4) return "-";
  return bbox.map((value) => Number(value).toFixed(5)).join(", ");
}

function stacAssetEntries(item) {
  return Object.entries(item?.assets || {});
}

function stacAssetLabel(name) {
  const labels = {
    raw: "原始轨迹文件",
    points: "标准化轨迹点",
    raw_points: "原始轨迹点",
    cleaned_tracks: "清洗后轨迹线",
    cleaned_points: "清洗后轨迹点",
    stay_points: "停留点",
    stay_points_with_poi: "带兴趣点的停留点",
    clusters: "停留聚类",
    routine_clusters: "常驻候选区域",
    poi: "兴趣点与建筑面",
    profile: "结构化画像",
    export_zip: "完整分析压缩包",
  };
  return labels[name] || name;
}

function stacAssetDescription(name, asset) {
  const descriptions = {
    raw: "用户上传的原始 GPX/GeoJSON 文件",
    points: "系统统一后的轨迹点 JSON",
    raw_points: "用于地图展示的原始轨迹点图层",
    cleaned_tracks: "清洗异常点后的轨迹线图层",
    cleaned_points: "清洗异常点后的轨迹点图层",
    stay_points: "根据停留距离和时间识别出的停留点",
    stay_points_with_poi: "带兴趣点语义匹配结果的停留点",
    clusters: "停留点空间聚类结果",
    routine_clusters: "符合常驻规则的候选区域",
    poi: "轨迹附近的兴趣点和建筑面数据",
    profile: "画像指标、标签、证据与语义信息",
    export_zip: "下载本次分析的全部产物",
  };
  return descriptions[name] || asset.type || "数据资源";
}

function stacPropertySummary(item) {
  const props = item?.properties || {};
  if (item?.collection === "datasets") {
    return [
      props["webgis:filename"] ? `文件：${props["webgis:filename"]}` : "",
      props["webgis:point_count"] != null ? `轨迹点：${props["webgis:point_count"]}` : "",
      props["webgis:user_count"] != null ? `用户数：${props["webgis:user_count"]}` : "",
    ].filter(Boolean).join("；") || "暂无额外属性。";
  }
  const summary = props["webgis:summary"] || {};
  return [
    props["webgis:dataset_id"] ? `来源数据集：${props["webgis:dataset_id"]}` : "",
    summary.cleaned_point_count != null ? `清洗后点数：${summary.cleaned_point_count}` : "",
    summary.stay_point_count != null ? `停留点：${summary.stay_point_count}` : "",
    summary.cluster_count != null ? `聚类：${summary.cluster_count}` : "",
    summary.dominant_motion_state ? `主要运动状态：${summary.dominant_motion_state}` : "",
  ].filter(Boolean).join("；") || "暂无额外属性。";
}

function openAsset(href) {
  if (!href) return;
  const separator = href.includes("?") ? "&" : "?";
  const tokenPart = authToken.value ? `${separator}token=${encodeURIComponent(authToken.value)}` : "";
  window.open(`${href}${tokenPart}`, "_blank", "noopener,noreferrer");
}

function selectExistingDataset(selectedId) {
  const item = datasets.value.find((dataset) => dataset.dataset_id === selectedId);
  if (!item) return;
  datasetId.value = item.dataset_id;
  fileName.value = item.filename;
  fileSource.value = "history";
  pointCount.value = item.point_count;
  analysisId.value = item.latest_analysis_id || "";
  profile.value = null;
  reportText.value = "-";
  chatAnswer.value = "-";
  chatHistory.value = [];
  closeDatasetDialog();
  showMessage(`已选择历史数据：${item.filename}`);
}

async function runAnalysis() {
  loading.value = true;
  try {
    const analysis = await requestJson(`${API_BASE}/analyze/${datasetId.value}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    });
    analysisId.value = analysis.analysis_id;
    await loadLayers();
    profile.value = await requestJson(`${API_BASE}/profile/${analysisId.value}`);
    reportText.value = "-";
    chatAnswer.value = "-";
    chatHistory.value = [];
    showMessage(`分析完成：停留点 ${analysis.summary.stay_point_count}，停留聚类 ${analysis.summary.cluster_count}`);
  } catch (error) {
    showMessage(`分析失败：${error.message}`);
  } finally {
    loading.value = false;
  }
}

async function loadLayers() {
  Object.values(mapLayers).forEach((layer) => map.removeLayer(layer));
  Object.keys(mapLayers).forEach((key) => delete mapLayers[key]);
  Object.keys(layerData).forEach((key) => delete layerData[key]);
  for (const item of layerOptions) {
    const geojson = await requestJson(`${API_BASE}/layers/${analysisId.value}/${item.name}`);
    layerData[item.name] = geojson;
    mapLayers[item.name] = L.geoJSON(geojson, {
      style:
        item.name === "cleaned"
          ? { color: "#1d4ed8", weight: 4 }
          : item.name === "poi"
            ? { color: "#0f766e", weight: 2, fillColor: "#14b8a6", fillOpacity: 0.14 }
            : undefined,
      pointToLayer: (feature, latlng) => {
        const color =
          item.name === "routine"
            ? "#7357d8"
            : item.name === "clusters"
              ? "#64748b"
            : item.name === "stays"
              ? "#d87613"
              : item.name === "poi"
                ? "#0f766e"
                : "#2563eb";
        return L.circleMarker(latlng, {
          radius: item.name === "routine" ? 14 : item.name === "clusters" ? 10 : item.name === "poi" ? 5 : 6,
          color,
          fillColor: color,
          fillOpacity: item.name === "routine" ? 0.72 : 0.58,
          weight: item.name === "routine" ? 2.5 : 1.5,
        });
      },
      onEachFeature: (feature, layer) => layer.bindPopup(popupContent(feature.properties || {})),
    });
    if (item.visible) mapLayers[item.name].addTo(map);
  }
  addRouteDirectionLayer();
  fitMap();
}

function geojsonPathCoordinates(geojson) {
  const coordinates = [];
  for (const feature of geojson?.features || []) {
    const geometry = feature.geometry || {};
    if (geometry.type === "LineString") {
      coordinates.push(...geometry.coordinates);
    }
    if (geometry.type === "MultiLineString") {
      geometry.coordinates.forEach((line) => coordinates.push(...line));
    }
  }
  return coordinates.filter((coord) => Array.isArray(coord) && coord.length >= 2);
}

function directionAngle(start, end) {
  const dx = end[0] - start[0];
  const dy = end[1] - start[1];
  return (Math.atan2(dy, dx) * 180) / Math.PI;
}

function addRouteDirectionLayer() {
  const coordinates = geojsonPathCoordinates(layerData.cleaned);
  if (coordinates.length < 2) return;

  const markers = [];
  const start = coordinates[0];
  const end = coordinates[coordinates.length - 1];
  markers.push(
    L.marker([start[1], start[0]], {
      icon: L.divIcon({
        className: "routePointIcon startIcon",
        html: "起",
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      }),
    }).bindPopup("轨迹起点"),
  );
  markers.push(
    L.marker([end[1], end[0]], {
      icon: L.divIcon({
        className: "routePointIcon endIcon",
        html: "终",
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      }),
    }).bindPopup("轨迹终点"),
  );

  const step = Math.max(2, Math.floor(coordinates.length / 8));
  for (let index = step; index < coordinates.length; index += step) {
    const previous = coordinates[index - 1];
    const current = coordinates[index];
    const angle = directionAngle(previous, current);
    markers.push(
      L.marker([current[1], current[0]], {
        interactive: false,
        icon: L.divIcon({
          className: "routeArrowIcon",
          html: `<span style="transform: rotate(${angle}deg)"></span>`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        }),
      }),
    );
  }

  mapLayers.direction = L.layerGroup(markers);
  if (layerOptions.find((item) => item.name === "cleaned")?.visible) {
    mapLayers.direction.addTo(map);
  }
}

function translateKey(key) {
  const names = {
    name: "名称",
    category: "OSM 类型",
    category_group: "语义分类",
    osm_type: "OSM 对象",
    geometry_type: "几何类型",
    is_area: "是否面要素",
    area_m2: "面积平方米",
    distance_m: "距离米",
    duration_min: "停留分钟",
    distance_from_prev_m: "前段距离 m",
    seconds_from_prev: "前段耗时 s",
    speed_kmh: "速度 km/h",
    speed: "原始速度",
    routine_min_visits: "常驻最少访问次数",
    routine_min_duration_min: "常驻累计停留阈值 min",
    area_type: "区域类型",
    is_routine_area: "是否常驻候选",
    tags: "OSM 标签",
  };
  return names[key] || key;
}

function translateValue(value) {
  const values = {
    node: "点",
    way: "道路/面",
    relation: "关系面",
    Point: "点",
    LineString: "线",
    Polygon: "面",
  };
  if (typeof value === "boolean") return value ? "是" : "否";
  if (value && typeof value === "object") {
    return Object.entries(value)
      .slice(0, 6)
      .map(([key, item]) => `${key}=${item}`)
      .join("，");
  }
  return values[value] || value || "-";
}

function popupContent(props) {
  return Object.entries(props)
    .slice(0, 10)
    .map(([key, value]) => `<strong>${translateKey(key)}</strong>: ${translateValue(value)}`)
    .join("<br />");
}

function toggleLayer(name) {
  const layer = mapLayers[name];
  if (!layer) return;
  const visible = layerOptions.find((item) => item.name === name)?.visible;
  visible ? layer.addTo(map) : map.removeLayer(layer);
  if (name === "cleaned" && mapLayers.direction) {
    visible ? mapLayers.direction.addTo(map) : map.removeLayer(mapLayers.direction);
  }
}

function fitMap() {
  const bounds = L.latLngBounds([]);
  for (const [name, layer] of Object.entries(mapLayers)) {
    if (name === "direction" || !map.hasLayer(layer)) continue;
    if (typeof layer.getBounds === "function") {
      const layerBounds = layer.getBounds();
      if (layerBounds.isValid()) {
        bounds.extend(layerBounds);
      }
    } else if (typeof layer.getLatLng === "function") {
      bounds.extend(layer.getLatLng());
    }
  }
  if (bounds.isValid()) {
    map.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
  }
}

async function generateReport() {
  showMessage("正在生成画像报告");
  const data = await requestJson(`${API_BASE}/profile/${analysisId.value}/report`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider: modelProvider.value }),
  });
  reportText.value = data.report_text;
  await loadLlmStatus();
  showMessage("画像报告已生成");
}

async function openReportDialog() {
  reportDialogOpen.value = true;
  if (reportText.value === "-") {
    await generateReport();
  }
}

async function openChartDialog() {
  chartDialogOpen.value = true;
  await nextTick();
  renderCharts();
}

async function askQuestion() {
  const currentQuestion = question.value.trim();
  if (!currentQuestion || chatPending.value) return;
  showMessage("正在询问画像助手");
  const historyPayload = chatHistory.value.slice(-12);
  chatHistory.value.push({ role: "user", content: currentQuestion });
  const pendingMessage = { role: "assistant", content: "", pending: true };
  chatHistory.value.push(pendingMessage);
  chatPending.value = true;
  question.value = "";
  try {
    const data = await requestJson(`${API_BASE}/chat/${analysisId.value}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: currentQuestion,
        history: historyPayload,
        provider: modelProvider.value,
      }),
    });
    pendingMessage.content = data.answer;
    delete pendingMessage.pending;
    chatAnswer.value = `${data.answer}\n\n证据：\n${data.evidence_refs.map((item) => `- ${item}`).join("\n")}`;
    await loadLlmStatus();
    showMessage("画像问答已完成");
  } catch (error) {
    pendingMessage.content = `问答失败：${error.message}`;
    delete pendingMessage.pending;
    showMessage(`问答失败：${error.message}`);
  } finally {
    chatPending.value = false;
  }
}

function renderCharts() {
  if (!metricChart.value || !poiChart.value) return;
  const metrics = profile.value?.metrics || {};
  echarts.init(metricChart.value).setOption({
    title: { text: "画像指标", left: 12, top: 8, textStyle: { fontSize: 14 } },
    radar: { indicator: [
      { name: "活动半径", max: 20 },
      { name: "日均出行", max: 50 },
      { name: "P85速度", max: 80 },
      { name: "规律性", max: 1 },
      { name: "停留点", max: 20 },
    ] },
    series: [{ type: "radar", data: [{ value: [
      metrics.activity_radius_km || 0,
      metrics.daily_distance_km_mean || 0,
      metrics.p85_speed_kmh || 0,
      metrics.regularity_score || 0,
      metrics.stay_point_count || 0,
    ] }] }],
  });
  const pois = profile.value?.top_poi_categories || [];
  echarts.init(poiChart.value).setOption({
    title: { text: "兴趣点偏好", left: 12, top: 8, textStyle: { fontSize: 14 } },
    tooltip: {},
    xAxis: { type: "category", data: pois.map((item) => item.category_group || item.category) },
    yAxis: { type: "value" },
    series: [{ type: "bar", data: pois.map((item) => item.weighted_duration_min) }],
  });
}

function initMap() {
  if (map) {
    map.invalidateSize();
    return;
  }
  map = L.map("map").setView([39.908, 116.397], 12);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);
}

onMounted(async () => {
  try {
    const data = await requestJson(`${API_BASE}/health`, { skipAuth: true });
    serviceText.value = `后端已连接 v${data.version}`;
  } catch {
    serviceText.value = "后端未连接";
  }
  try {
    const data = await requestJson(`${API_BASE}/auth/challenge`, { skipAuth: true });
    adminChallengeQuestion.value = data.question || adminChallengeQuestion.value;
  } catch {
    adminChallengeQuestion.value = "管理员验证问题读取失败";
  }
  if (authToken.value) {
    try {
      currentUser.value = await requestJson(`${API_BASE}/auth/me`);
      localStorage.setItem(CURRENT_USER_KEY, JSON.stringify(currentUser.value));
    } catch {
      currentUser.value = null;
      authToken.value = "";
      localStorage.removeItem(AUTH_TOKEN_KEY);
      localStorage.removeItem(CURRENT_USER_KEY);
    }
  } else {
    currentUser.value = null;
    localStorage.removeItem(CURRENT_USER_KEY);
  }
  if (currentUser.value) nextTick(initMap);
  if (currentUser.value) loadDatasets();
  if (currentUser.value) loadLlmStatus();
});
</script>
