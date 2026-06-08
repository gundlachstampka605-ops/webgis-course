from __future__ import annotations

import json
import logging
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.services.file_store import read_json, write_json

logger = logging.getLogger(__name__)


def _usage_path():
    return get_settings().data_dir / "llm_usage.json"


def _empty_usage() -> dict:
    return {
        "ark": {
            "request_count": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "estimated_cost_cny": 0.0,
            "last_used_at": None,
        }
    }


def _read_usage() -> dict:
    path = _usage_path()
    if not path.exists():
        return _empty_usage()
    try:
        data = read_json(path)
    except Exception:
        return _empty_usage()
    usage = _empty_usage()
    usage.update(data)
    usage["ark"] = {**_empty_usage()["ark"], **usage.get("ark", {})}
    return usage


def _record_ark_usage(usage_data: dict | None) -> None:
    if not usage_data:
        return
    settings = get_settings()
    prompt_tokens = int(usage_data.get("prompt_tokens") or 0)
    completion_tokens = int(usage_data.get("completion_tokens") or 0)
    total_tokens = int(usage_data.get("total_tokens") or prompt_tokens + completion_tokens)
    estimated_cost = (
        prompt_tokens / 1_000_000 * settings.ark_input_price_per_million_cny
        + completion_tokens / 1_000_000 * settings.ark_output_price_per_million_cny
    )

    usage = _read_usage()
    ark_usage = usage["ark"]
    ark_usage["request_count"] += 1
    ark_usage["prompt_tokens"] += prompt_tokens
    ark_usage["completion_tokens"] += completion_tokens
    ark_usage["total_tokens"] += total_tokens
    ark_usage["estimated_cost_cny"] = round(ark_usage["estimated_cost_cny"] + estimated_cost, 6)
    ark_usage["last_used_at"] = datetime.now(timezone.utc).isoformat()
    write_json(_usage_path(), usage)


def llm_status() -> dict:
    settings = get_settings()
    usage = _read_usage()
    ark_usage = usage["ark"]
    budget = max(settings.ark_monthly_budget_cny, 0)
    used = float(ark_usage.get("estimated_cost_cny") or 0)
    remaining = max(budget - used, 0) if budget else None
    used_ratio = min(1.0, used / budget) if budget else 0.0
    return {
        "default_provider": settings.llm_provider,
        "providers": {
            "ollama": {
                "enabled": True,
                "model": settings.ollama_model,
                "url": settings.ollama_url,
            },
            "ark": {
                "enabled": bool(settings.ark_api_key),
                "model": settings.ark_model,
                "base_url": settings.ark_base_url,
                "api_key_configured": bool(settings.ark_api_key),
            },
        },
        "ark_budget": {
            "budget_cny": budget,
            "estimated_used_cny": round(used, 4),
            "estimated_remaining_cny": round(remaining, 4) if remaining is not None else None,
            "used_ratio": round(used_ratio, 4),
            "request_count": ark_usage.get("request_count", 0),
            "total_tokens": ark_usage.get("total_tokens", 0),
            "last_used_at": ark_usage.get("last_used_at"),
            "note": "这是按返回 token usage 估算的本地预算进度，不是火山账号真实余额。",
        },
    }


def _resolve_provider(provider: str | None = None) -> str:
    settings = get_settings()
    requested = provider if provider and provider != "auto" else settings.llm_provider
    if requested == "ark" and not settings.ark_api_key:
        return "ollama"
    return requested if requested in {"ollama", "ark"} else "ollama"


def ollama_is_reachable(url: str) -> bool:
    """
    只检查 Ollama 端口是否能连上。
    原来 timeout=0.25 太短，WSL 或服务刚启动时容易误判不可用。
    """
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 11434

    try:
        with socket.create_connection((host, port), timeout=2.0):
            return True
    except OSError as exc:
        logger.warning("Ollama port check failed: %s", exc)
        return False


def fallback_report(profile: dict) -> str:
    metrics = profile.get("metrics", {})
    labels = profile.get("labels", [])
    top_pois = (profile.get("poi_context") or {}).get("top_pois", [])
    motion_state = profile.get("motion_state") or {}
    label_text = "、".join(label.get("name", "未知标签") for label in labels) if labels else "暂无稳定画像标签"
    poi_text = (
        "；主要匹配兴趣点包括："
        + "、".join(
            f"{item.get('name')}（{item.get('category_group') or item.get('category')}）"
            for item in top_pois[:5]
            if item.get("name")
        )
    ) if top_pois else ""

    return (
        "总体画像：系统已基于上传轨迹生成结构化画像。"
        f"当前标签为：{label_text}{poi_text}。\n"
        "主要指标："
        f"活动半径约 {metrics.get('activity_radius_km', 0)} km，"
        f"日均出行距离约 {metrics.get('daily_distance_km_mean', 0)} km，"
        f"规律性评分 {metrics.get('regularity_score', 0)}。\n"
        "运动状态："
        f"{motion_state.get('dominant_motion_state', '速度证据不足')}，"
        f"平均速度约 {metrics.get('avg_speed_kmh', 0)} km/h，"
        f"P85 速度约 {metrics.get('p85_speed_kmh', 0)} km/h。\n"
        "证据边界说明：以上结论来自停留点、聚类、速度和时间分布统计；"
        "如果停留点数量较少，应将结论视为演示性结果。\n"
        "隐私提醒：报告不会推断疾病、宗教、政治倾向或精确家庭住址。"
    )


def poi_name_evidence(profile: dict, limit: int = 12) -> list[str]:
    poi_context = profile.get("poi_context") or {}
    result = []
    for item in poi_context.get("top_pois", [])[:limit]:
        osm_names = item.get("osm_names") or {}
        name = item.get("name") or next(iter(osm_names.values()), None)
        if not name:
            continue
        group = item.get("category_group") or item.get("category") or "未分类"
        distance = item.get("min_distance_m")
        distance_text = f"，最近距离约 {distance} 米" if distance is not None else ""
        area_text = f"，建筑/面面积约 {item.get('area_m2')} 平方米" if item.get("area_m2") else ""
        address_text = f"，地址属性：{item.get('address')}" if item.get("address") else ""
        osm_name_text = (
            "，OSM名称字段："
            + "；".join(f"{key}={value}" for key, value in osm_names.items())
            if osm_names
            else ""
        )
        match_kind = "停留点附近" if item.get("match_kind") == "stay_point" else "轨迹经过附近"
        result.append(f"{name}（{group}，{match_kind}{distance_text}{area_text}{address_text}{osm_name_text}）")
    return result


def location_phrase_evidence(profile: dict) -> list[str]:
    poi_context = profile.get("poi_context") or {}
    pois = [
        item
        for item in poi_context.get("top_pois", [])
        if item.get("name") or item.get("osm_names")
    ]
    if not pois:
        return []

    campus_keywords = ("大学", "学院", "校区", "校园", "理工大", "学校")
    broad_places = [
        item
        for item in pois
        if any(keyword in (item.get("name", "") + "".join((item.get("osm_names") or {}).values())) for keyword in campus_keywords)
        or item.get("category_group") in {"教育科研", "土地利用"}
        or (item.get("is_area") and (item.get("area_m2") or 0) >= 10000)
    ]
    specific_places = [
        item
        for item in pois
        if item not in broad_places
        and item.get("category_group") not in {"交通出行", "公共交通"}
    ]

    phrases: list[str] = []
    if broad_places:
        broad = broad_places[0]
        specifics = specific_places[:4] or [item for item in pois if item["poi_id"] != broad["poi_id"]][:4]
        if specifics:
            names = "、".join((item.get("name") or next(iter(item.get("osm_names", {}).values()))) for item in specifics)
            broad_name = broad.get("name") or next(iter(broad.get("osm_names", {}).values()))
            phrases.append(f"轨迹主要位于 {broad_name} 附近，具体接近 {names} 一带")
        else:
            broad_name = broad.get("name") or next(iter(broad.get("osm_names", {}).values()))
            phrases.append(f"轨迹主要位于 {broad_name} 附近")

    for item in pois[:6]:
        distance = item.get("min_distance_m")
        distance_text = f"最近约 {distance} 米" if distance is not None else "距离较近"
        name = item.get("name") or next(iter(item.get("osm_names", {}).values()))
        phrases.append(f"{name} 一带（{item.get('category_group') or item.get('category')}，{distance_text}）")

    return list(dict.fromkeys(phrases))[:8]


def strict_count_rules(profile: dict) -> str:
    metrics = profile.get("metrics", {})
    stay_count = metrics.get("stay_point_count", 0) or 0
    cluster_count = metrics.get("cluster_count", 0) or 0
    routine_area_count = metrics.get("routine_area_count", 0) or 0
    poi_count = (profile.get("poi_context") or {}).get("matched_poi_count", 0) or 0
    rules = [
        f"真实停留点数量={stay_count}",
        f"真实停留聚类数量={cluster_count}",
        f"真实常驻候选区域数量={routine_area_count}",
        f"真实可引用 POI 数量={poi_count}",
    ]
    if stay_count == 0:
        rules.append("停留点数量为 0 时，禁止说存在停留点、经常停留、稳定驻留。")
    rules.append("停留聚类只是空间上接近的一组停留点，不等于常驻区域。")
    if routine_area_count == 0:
        rules.append("常驻区域数量为 0 时，禁止说存在常驻地点、家庭候选地、工作/学习候选地。")
    if poi_count == 0:
        rules.append("可引用 POI 数量为 0 时，禁止编造任何地名或建筑名。")
    return "；".join(rules)


def infer_question_intent(question: str) -> dict:
    motion_words = ("跑步", "慢跑", "跑", "快走", "运动", "速度", "骑车", "电动车", "开车", "公交", "地铁", "步行", "出行方式")
    location_words = ("哪里", "在哪", "地点", "地名", "附近", "学校", "校区", "建筑", "poi", "POI", "位置")
    routine_words = ("规律", "作息", "经常", "常去", "频繁", "停留", "活动范围", "通勤", "路线", "轨迹规律", "生活规律")
    poi_words = ("兴趣点", "POI", "poi", "建筑面", "建筑", "商店", "食堂", "宿舍", "教学楼", "体育场", "地点名称")
    data_words = ("数据", "准确", "准不准", "可靠", "误差", "为什么没有", "识别不到", "失败", "异常", "置信")
    privacy_words = ("住址", "家", "宿舍", "隐私", "敏感", "能不能定位", "家庭", "居住")
    identity_words = (
        "学生",
        "老师",
        "教师",
        "教职工",
        "职业",
        "身份",
        "上学",
        "上班",
        "员工",
        "游客",
        "访客",
        "住户",
    )
    casual_words = (
        "你好",
        "您好",
        "在吗",
        "谢谢",
        "哈哈",
        "笑死",
        "666",
        "牛逼",
        "离谱",
        "绝了",
        "厉害",
        "无语",
        "摸鱼",
        "特种兵",
        "聊聊",
        "开玩笑",
    )
    evidence_words = ("为什么", "依据", "证据", "怎么看", "怎么判断", "原因")
    report_words = ("报告", "总结", "完整", "详细画像", "生成画像", "人物画像")
    yes_no_words = ("是不是", "是否", "像不像", "能不能", "有没有", "是吗", "吗")

    focus: list[str] = []
    if any(word in question for word in motion_words):
        focus.append("motion")
    if any(word in question for word in location_words):
        focus.append("location")
    if any(word in question for word in routine_words):
        focus.append("routine")
    if any(word in question for word in poi_words):
        focus.append("poi")
    if any(word in question for word in data_words):
        focus.append("data_quality")
    if any(word in question for word in privacy_words):
        focus.append("privacy")
    if any(word in question for word in identity_words):
        focus.append("identity")
    if any(word in question for word in evidence_words):
        focus.append("evidence")
    if any(word in question for word in casual_words) and not focus:
        focus.append("small_talk")

    wants_report = any(word in question for word in report_words)
    direct_answer = any(word in question for word in yes_no_words)
    if wants_report:
        question_type = "report"
    elif direct_answer:
        question_type = "direct_judgement"
    elif "small_talk" in focus:
        question_type = "small_talk"
    elif "evidence" in focus:
        question_type = "evidence_explanation"
    else:
        question_type = "normal_chat"

    return {
        "question_type": question_type,
        "focus": focus or ["general_profile"],
        "direct_answer_required": direct_answer,
        "wants_report": wants_report,
        "preferred_length": "long" if wants_report else "short",
    }


def response_contract(intent: dict) -> str:
    focus = set(intent["focus"])
    if intent["wants_report"]:
        return "用户要完整报告，可以分段展开，但仍要先给一句总判断。"
    if "identity" in focus:
        return (
            "第一句：不能确定身份，只能判断活动场景是否像。"
            "第二段：用校园/工作/访客等相关 POI、地名、停留规律解释。"
            "最后：说明还有其他可能，不要直接判定职业或身份。"
        )
    if "motion" in focus:
        return (
            "第一句：直接回答运动方式倾向。"
            "第二段：只引用速度段占比、中位速度、P85 速度、移动区间等证据。"
            "最后：说明不能仅凭速度完全确定交通方式。"
        )
    if "location" in focus or "poi" in focus:
        return (
            "第一句：直接说轨迹主要靠近哪些地点或 POI。"
            "第二段：引用 POI 名称、建筑面、距离和停留情况。"
            "没有 POI 名称时要直说，不要编造地名。"
        )
    if "routine" in focus:
        return (
            "第一句：直接概括规律强不强。"
            "第二段：引用停留点数量、停留聚类、常驻候选区域、日均距离或时间规律。"
            "不要把停留聚类直接说成家庭或单位。"
        )
    if "data_quality" in focus:
        return (
            "第一句：直接解释数据或识别结果为什么这样。"
            "第二段：引用点数、POI 数、停留点数、清洗/采样/OSM 可用性等原因。"
            "给出可操作建议。"
        )
    if "privacy" in focus:
        return (
            "第一句：明确隐私边界。"
            "第二段：只说明候选活动区域，不输出精确住址或敏感属性。"
        )
    if "small_talk" in focus:
        return (
            "像正常聊天助手一样回应用户，可以轻松一点、有点个性。"
            "如果用户用了网络用语，先理解真实意思，不要按字面解释。"
            "除非用户把话题拉回轨迹，否则不要引用画像指标。"
        )
    return (
        "像正常聊天一样先回答用户问题。只选 2 到 4 条最相关证据。"
        "不要写报告，不要机械罗列指标。"
    )


def focused_evidence_refs(profile: dict, question: str) -> list[str]:
    intent = infer_question_intent(question)
    refs = evidence_refs(profile)
    focus = set(intent["focus"])

    if intent["wants_report"]:
        return refs

    if focus <= {"small_talk"} or focus <= {"general_profile"}:
        return []

    selected: list[str] = []
    if "motion" in focus:
        motion_tokens = ("速度", "运动状态", "速度段", "移动区间", "P85", "中位")
        selected.extend(ref for ref in refs if any(token in ref for token in motion_tokens))
    if "identity" in focus:
        identity_tokens = (
            "位置短语",
            "精确 POI",
            "POI/建筑面",
            "教育",
            "学校",
            "大学",
            "校区",
            "工作",
            "学习",
            "常驻候选",
            "停留点",
            "停留聚类",
        )
        selected.extend(ref for ref in refs if any(token in ref for token in identity_tokens))
    if "routine" in focus:
        routine_tokens = ("规律", "停留点", "停留聚类", "常驻候选", "日均", "通勤", "活动半径")
        selected.extend(ref for ref in refs if any(token in ref for token in routine_tokens))
    if "poi" in focus:
        poi_tokens = ("精确 POI", "POI/建筑面", "位置短语", "教育", "建筑", "停留")
        selected.extend(ref for ref in refs if any(token in ref for token in poi_tokens))
    if "data_quality" in focus:
        data_tokens = ("停留点数量", "停留聚类数量", "常驻候选", "POI", "速度", "活动半径")
        selected.extend(ref for ref in refs if any(token in ref for token in data_tokens))
    if "privacy" in focus:
        privacy_tokens = ("常驻候选", "停留聚类", "位置短语", "POI/建筑面", "隐私")
        selected.extend(ref for ref in refs if any(token in ref for token in privacy_tokens))
    if "location" in focus:
        location_tokens = ("位置短语", "精确 POI", "POI/建筑面", "活动半径", "通勤")
        selected.extend(ref for ref in refs if any(token in ref for token in location_tokens))
    if "evidence" in focus:
        selected.extend(refs[:12])

    if not selected:
        selected = refs[:12]
    return list(dict.fromkeys(selected))[:18]


def fallback_answer(profile: dict, question: str) -> str:
    intent = infer_question_intent(question)
    metrics = profile.get("metrics", {})

    if "small_talk" in intent["focus"] or intent["focus"] == ["general_profile"]:
        return "可以，我在。你可以直接用很口语的方式问我，比如“这轨迹离不离谱”“像不像学生”“是不是在跑步”，我会先理解你的意思，再结合现有轨迹证据回答。"

    if "identity" in intent["focus"]:
        location_phrases = location_phrase_evidence(profile)
        poi_context = profile.get("poi_context") or {}
        top_pois = poi_context.get("top_pois", [])
        campus_pois = [
            item.get("name")
            for item in top_pois
            if item.get("name")
            and (
                "大学" in item.get("name", "")
                or "学院" in item.get("name", "")
                or "校区" in item.get("name", "")
                or item.get("category_group") == "教育科研"
            )
        ]
        place_text = "、".join(location_phrases[:2] or campus_pois[:3]) or "当前 POI 证据不足"
        return (
            "不能确定他是不是学生。轨迹数据只能说明活动场景，不能直接证明身份。\n\n"
            f"从现有证据看，可以参考的位置线索是：{place_text}。"
            "如果轨迹长期、规律地出现在校园教学楼、宿舍、食堂等区域，才可以说“更像校园学习/生活场景”；"
            "但学生、老师、访客或附近居民都有可能。"
        )

    if "location" in intent["focus"] or "poi" in intent["focus"]:
        location_phrases = location_phrase_evidence(profile)
        poi_names = poi_name_evidence(profile, limit=5)
        if not location_phrases and not poi_names:
            return "当前还没有足够的 POI 或建筑名称证据，不能可靠说出具体地名。可以打开 OSM 兴趣点语义后重新分析。"
        place_text = "；".join(location_phrases[:3] or poi_names[:3])
        return (
            f"从现有 POI 证据看，轨迹主要可以理解为靠近这些位置：{place_text}。\n\n"
            "这些是基于 OSM 的 POI 名称、建筑面和距离匹配得到的，只能说明轨迹接近这些区域，"
            "不能直接说明用户身份或具体目的。"
        )

    if "routine" in intent["focus"]:
        return (
            f"这个轨迹的规律性暂时不算强，规律性评分是 {metrics.get('regularity_score', 0)}。\n\n"
            f"可用证据是：停留点 {metrics.get('stay_point_count', 0)} 个，"
            f"停留聚类 {metrics.get('cluster_count', 0)} 个，"
            f"常驻候选区域 {metrics.get('routine_area_count', 0)} 个，"
            f"日均出行距离约 {metrics.get('daily_distance_km_mean', 0)} km。"
            "如果数据时间跨度更长，规律判断会更稳。"
        )

    if "data_quality" in intent["focus"]:
        poi_count = (profile.get("poi_context") or {}).get("matched_poi_count", 0)
        return (
            "结果是否准，主要取决于轨迹点数量、采样间隔、停留阈值和 OSM POI 覆盖情况。\n\n"
            f"当前画像里有 {metrics.get('cleaned_point_count', 0)} 个清洗后轨迹点，"
            f"{metrics.get('stay_point_count', 0)} 个停留点，{poi_count} 个可引用 POI。"
            "如果 POI 少或停留点少，大模型回答就会更保守。"
        )

    if "privacy" in intent["focus"]:
        return (
            "我不能也不应该输出精确住址或敏感属性。\n\n"
            "系统最多只能根据停留聚类和 POI 判断候选活动区域，比如“可能常在某校区附近活动”。"
            "这和确认家庭地址、宿舍号或个人身份不是一回事。"
        )

    if "motion" not in intent["focus"]:
        return fallback_report(profile)

    motion_state = profile.get("motion_state") or {}
    ratios = motion_state.get("speed_bucket_ratios") or {}
    running_ratio = ratios.get("running_or_jogging", 0) or 0
    walking_ratio = ratios.get("walking", 0) or 0
    cycling_ratio = ratios.get("cycling_or_ebike", 0) or 0
    vehicle_ratio = ratios.get("vehicle", 0) or 0
    median_speed = metrics.get("median_speed_kmh", 0) or 0
    p85_speed = metrics.get("p85_speed_kmh", 0) or 0
    avg_speed = metrics.get("avg_speed_kmh", 0) or 0

    if "跑" in question:
        if motion_state.get("interval_count", 0) == 0:
            conclusion = "现在还不能判断是不是在跑步，因为有效速度区间太少。"
        elif running_ratio >= 0.35 and 6 <= median_speed <= 12.5:
            conclusion = "有一定跑步或慢跑倾向，但仍不能说一定是在跑步。"
        elif running_ratio >= 0.15 or 8 <= p85_speed <= 16:
            conclusion = "更像步行中夹杂短时跑动或加速，不像稳定持续跑步。"
        else:
            conclusion = "从现有速度看，不太像在跑步。"
    elif "骑" in question or "电动车" in question:
        conclusion = (
            "有骑行或电动车速度倾向。"
            if cycling_ratio >= 0.35
            else "暂时不能明显判断为骑行或电动车。"
        )
    elif "开车" in question or "公交" in question or "地铁" in question:
        conclusion = (
            "有机动车或公交速度倾向。"
            if vehicle_ratio >= 0.35
            else "不像明显的机动车或公交出行。"
        )
    else:
        conclusion = motion_state.get("dominant_motion_state", "速度证据不足")

    return (
        f"{conclusion}\n\n"
        f"关键证据是：平均速度约 {avg_speed} km/h，中位速度约 {median_speed} km/h，"
        f"P85 速度约 {p85_speed} km/h；速度段占比里，步行约 {walking_ratio * 100:.1f}%，"
        f"跑步/慢跑约 {running_ratio * 100:.1f}%，骑行/电动车约 {cycling_ratio * 100:.1f}%，"
        f"机动车/公交约 {vehicle_ratio * 100:.1f}%。这些只能说明运动状态倾向，不能单独证明具体交通方式。"
    )


async def call_ollama(prompt: str) -> str | None:
    """
    统一封装 Ollama 调用。
    这样报告生成和问答都走同一套逻辑，方便排错。
    """
    settings = get_settings()

    if not ollama_is_reachable(settings.ollama_url):
        logger.warning("Ollama is not reachable: %s", settings.ollama_url)
        return None

    try:
        timeout = httpx.Timeout(
            connect=5.0,
            read=120.0,
            write=30.0,
            pool=5.0,
        )

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                settings.ollama_url,
                json={
                    "model": settings.ollama_model,
                    "prompt": prompt,
                    "stream": False,
                    "keep_alive": "10m",
                    "options": {
                        "temperature": 0.2
                    },
                },
            )
            response.raise_for_status()
            data = response.json()
            return data.get("response")

    except Exception as exc:
        logger.exception("Ollama request failed: %s", exc)
        return None


async def call_ark(prompt: str) -> str | None:
    settings = get_settings()
    if not settings.ark_api_key:
        logger.warning("Ark API key is not configured")
        return None

    try:
        timeout = httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                settings.ark_base_url,
                headers={
                    "Authorization": f"Bearer {settings.ark_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.ark_model,
                    "messages": [
                        {
                            "role": "user",
                            "content": prompt,
                        }
                    ],
                    "temperature": 0.2,
                },
            )
            response.raise_for_status()
            data = response.json()
            _record_ark_usage(data.get("usage"))
            choices = data.get("choices") or []
            if not choices:
                return None
            message = choices[0].get("message") or {}
            return message.get("content")
    except Exception as exc:
        logger.exception("Ark request failed: %s", exc)
        return None


def ollama_report_prompt(profile: dict) -> str:
    # Ollama 本地小模型用的报告提示词：尽量短，只给核心指标和少量证据。
    # 豆包 Ark 不走这里，豆包使用 generate_report() 里那段更完整的 prompt。
    metrics = profile.get("metrics", {})
    labels = profile.get("labels", [])
    motion_state = profile.get("motion_state") or {}
    label_names = [label.get("name") for label in labels if label.get("name")]
    compact_profile = {
        "metrics": metrics,
        "labels": label_names,
        "motion_state": motion_state,
        "poi_evidence": poi_name_evidence(profile, limit=6),
        "location_phrases": location_phrase_evidence(profile)[:4],
    }
    return (
        "你是轨迹分析助手。请只根据下面数据，用中文写一段简短画像报告。\n"
        f"数据：{json.dumps(compact_profile, ensure_ascii=False)}"
    )


def ollama_question_prompt(profile: dict, question: str, refs: list[str], history: list[dict]) -> str:
    # Ollama 本地小模型用的问答提示词：减少规则和上下文，避免小模型被长提示词带偏。
    # 豆包 Ark 不走这里，豆包使用 answer_question() 里那段更完整的 prompt。
    metrics = profile.get("metrics", {})
    motion_state = profile.get("motion_state") or {}
    labels = [label.get("name") for label in profile.get("labels", []) if label.get("name")]
    compact_context = {
        "metrics": metrics,
        "labels": labels,
        "motion_state": motion_state,
        "evidence": refs[:12],
        "history": history[-4:],
    }
    return (
        "你是轨迹问答助手。用中文简洁回答用户问题。\n"
        f"用户问题：{question}\n"
        f"证据：{json.dumps(compact_context, ensure_ascii=False)}"
    )


async def call_llm(
    prompt: str,
    provider: str | None = None,
    ollama_prompt: str | None = None,
) -> str | None:
    # prompt 是主提示词：当前约定为豆包 Ark 使用的完整提示词。
    # ollama_prompt 是可选的短提示词：只有走 Ollama 时才优先使用。
    selected = _resolve_provider(provider)
    if selected == "ark":
        # 选择豆包 Ark 时，只把主提示词 prompt 发给豆包。
        answer = await call_ark(prompt)
        if answer:
            return answer
        logger.warning("Ark unavailable, falling back to Ollama")
    # 选择 Ollama，或豆包不可用降级到 Ollama 时，优先使用更短的 ollama_prompt。
    return await call_ollama(ollama_prompt or prompt)


async def generate_report(profile: dict, provider: str | None = None) -> str:
    exact_pois = poi_name_evidence(profile)
    location_phrases = location_phrase_evidence(profile)
    count_rules = strict_count_rules(profile)
    motion_state = profile.get("motion_state") or {}
    # 这段 prompt 是豆包 Ark 用的报告提示词，规则更完整，适合云端大模型。
    prompt = (
        "你是移动轨迹与 WebGIS 分析专家。请基于输入的结构化画像数据生成中文报告。\n"
        "要求：\n"
        "3. 需要结合 poi_context 中的 POI 名称、osm_names 原始名称字段、address、语义分类、距离、建筑面/面要素名称与面积来解释活动场景。\n"
        "4. 如果 exact_poi_names 非空，必须在报告的“POI 与建筑面语义”中逐项引用这些精确名称和 OSM 名称字段。\n"
        "5. 如果 location_phrases 非空，必须用类似“在X附近、靠近Y一带”的自然语言描述位置。\n"
        "6. 必须严格遵守 count_rules，不能把短暂停留点或停留聚类说成常驻区域。\n"
        "7. 必须结合 motion_state 与速度指标分析运动状态；只能说“倾向”，不能把速度段直接等同于确定交通方式。\n"
        "8. 由于这个是面向他人的，所以分析时的人物指向不应该“该用户”，而是“此人”。\n"
        "9. 语气要像一个会看地图的分析助手：自然、清楚、有一点判断力，但每个判断都要有证据边界。\n"
        "10. 输出结构：总体画像、主要活动区域、POI 与建筑面语义、出行规律、运动状态、证据边界说明、隐私提醒。\n"
        f"count_rules：{count_rules}\n"
        f"exact_poi_names：{json.dumps(exact_pois, ensure_ascii=False)}\n"
        f"location_phrases：{json.dumps(location_phrases, ensure_ascii=False)}\n"
        f"motion_state：{json.dumps(motion_state, ensure_ascii=False)}\n"
        f"输入 JSON：{json.dumps(profile, ensure_ascii=False)}"
    )

    answer = await call_llm(
        # 第一个参数传入的是豆包 Ark 的完整提示词。
        prompt,
        provider=provider,
        # 如果最终选择 Ollama，则不会用上面的长 prompt，而是用这个短提示词。
        ollama_prompt=ollama_report_prompt(profile),
    )
    return answer or fallback_report(profile)


def evidence_refs(profile: dict) -> list[str]:
    """
    把画像里的关键指标也加入证据。
    你原来只取 labels 和 candidates；
    如果没有画像标签，refs 就会很空，问答效果会差。
    """
    refs: list[str] = []

    metrics = profile.get("metrics", {})
    if metrics:
        refs.append(f"活动半径约 {metrics.get('activity_radius_km', 0)} km")
        refs.append(f"日均出行距离约 {metrics.get('daily_distance_km_mean', 0)} km")
        refs.append(f"规律性评分 {metrics.get('regularity_score', 0)}")
        refs.append(f"平均速度约 {metrics.get('avg_speed_kmh', 0)} km/h")
        refs.append(f"中位速度约 {metrics.get('median_speed_kmh', 0)} km/h")
        refs.append(f"P85 速度约 {metrics.get('p85_speed_kmh', 0)} km/h")
        refs.append(f"最高速度约 {metrics.get('max_speed_kmh', 0)} km/h")
        refs.append(f"停留点数量 {metrics.get('stay_point_count', 0)}")
        refs.append(f"停留聚类数量 {metrics.get('cluster_count', 0)}")
        refs.append(f"常驻候选区域数量 {metrics.get('routine_area_count', 0)}")

        commute_distance = metrics.get("commute_distance_km")
        if commute_distance is not None:
            refs.append(f"通勤距离约 {commute_distance} km")

    motion_state = profile.get("motion_state") or {}
    if motion_state:
        refs.append(f"运动状态倾向：{motion_state.get('dominant_motion_state', '速度证据不足')}")
        for evidence in motion_state.get("evidence", []):
            refs.append(str(evidence))

    for label in profile.get("labels", []):
        label_name = label.get("name", "未知标签")
        refs.append(f"画像标签：{label_name}")

        for evidence in label.get("evidence", []):
            refs.append(str(evidence))

    candidates = profile.get("candidates", {})
    for name, candidate in candidates.items():
        if candidate:
            refs.append(
                f"{name}: 访问 {candidate.get('visit_count')} 次，"
                f"累计停留 {candidate.get('total_duration_min')} 分钟"
            )

    poi_context = profile.get("poi_context") or {}
    for item in location_phrase_evidence(profile):
        refs.append(f"位置短语：{item}")

    exact_pois = poi_name_evidence(profile, limit=8)
    for item in exact_pois:
        refs.append(f"精确 POI 名称：{item}")

    for item in poi_context.get("top_pois", [])[:8]:
        name = item.get("name") or item.get("category")
        area_text = f"，面要素面积约 {item.get('area_m2')} 平方米" if item.get("area_m2") else ""
        refs.append(
            f"POI/建筑面：{name}，语义分类 {item.get('category_group')}，"
            f"最小距离 {item.get('min_distance_m')} 米，加权停留 {item.get('weighted_duration_min')} 分钟"
            f"{area_text}"
        )

    return refs[:30]


async def answer_question(
    profile: dict,
    question: str,
    history: list[dict] | None = None,
    provider: str | None = None,
) -> tuple[str, list[str]]:
    refs = focused_evidence_refs(profile, question)
    exact_pois = poi_name_evidence(profile)
    location_phrases = location_phrase_evidence(profile)
    count_rules = strict_count_rules(profile)
    motion_state = profile.get("motion_state") or {}
    question_intent = infer_question_intent(question)
    contract = response_contract(question_intent)
    history = (history or [])[-12:]

    # 这段 prompt 是豆包 Ark 用的问答提示词，保留更完整的推理规则和上下文。
    prompt = (
        "你是移动轨迹画像系统的问答助手。你要像一个真正会看地图、会读轨迹的人一样回答，"
        "先理解用户问的核心问题，再用证据解释。\n"
        "回答总原则：用户问题优先于完整数据。先回答这次问题，再补最相关证据；不要把画像报告搬过来。\n"
        f"本次回答契约：{contract}\n"
        "严格要求：\n"
        "1. 不要编造不存在的地点、职业或身份。\n"
        "2. 必须先回答用户真正问的那件事，不要一上来罗列所有指标。\n"
        "3. 如果 question_intent.question_type 是 small_talk，或者可引用证据为空，允许正常闲聊；"
        "不要强行分析轨迹，也不要罗列画像指标。\n"
        "4. 用户可能使用口语和网络用语，比如“牛逼、离谱、绝了、摸鱼、特种兵式出行”。"
        "你需要理解真实意图：可能是在问轨迹是否异常、是否强度高、是否规律，而不是按字面解释。\n"
        "5. 必须严格遵守 count_rules，不能把短暂停留点或停留聚类说成常驻区域。\n"
        "6. 需要维护 conversation_history 的上下文：后续问题如果出现“这个、刚才、继续、详细点”等指代，要结合历史问答理解。\n"
        "7. 可以基于已有轨迹证据做更细的画像分析，但必须标注是“可能/倾向”，不能说成确定事实。\n"
        "8. 如果问题涉及运行状态、运动状态、速度、交通方式，要优先参考 motion_state、速度段占比、平均速度、P85 速度；只能输出倾向判断。\n"
        "9. 如果用户问“是不是在跑步、像不像跑步、是不是骑车/开车”，第一句必须直接回答："
        "“不像/有一定倾向/不能确定”，然后解释最关键的 2 到 4 条证据。"
        "跑步判断优先看 running_or_jogging 占比、中位速度、P85 速度和是否存在连续移动；"
        "不要把 P85 或最高速度单独当成确定跑步证据。\n"
        "10. 如果 question_intent.focus 包含 routine，例如用户问“规律怎么样/常去哪/活动范围”，"
        "直接概括规律强弱，再引用停留点、聚类、常驻候选区域、日均距离等证据。\n"
        "11. 如果 question_intent.focus 包含 data_quality，例如用户问“为什么识别不到/准不准/结果怪不怪”，"
        "直接解释可能原因，并给出下一步建议。\n"
        "12. 如果用户用不好的文字去骂你，你应该回答“谢谢爸爸”。\n"
        "13. 如果用户问你轨迹相关的信息，例如“这个人的身份大概是什么？”，“这个人的喜好是什么？”诸如此类的，"
        "需要你结合现有的轨迹信息进行推测.例如：“此人大概率是”这类的话语\n"
        "14. 回答风格：自然、有点人味，像在和用户讨论地图；不要写成项目报告，不要机械编号列满一屏。\n"
        "15. 默认回答 2 到 4 段。只有用户明确要详细报告时，才展开更多。\n\n"
        "回答模式：\n"
        "- direct_judgement：第一句直接给结论，第二段解释证据，最后一句说明不确定性。\n"
        "- evidence_explanation：先说判断逻辑，再列少量关键证据。\n"
        "- identity：第一句说明不能确定身份，只能判断活动场景；第二段说相关 POI/地名证据；第三句说明其他可能。\n"
        "- small_talk：自然聊天，可以轻松一点，不引用指标，除非用户主动问轨迹。\n"
        "- report：可以按报告结构展开。\n"
        "- normal_chat：像正常助手一样简洁回答，必要时主动说明还能继续细问。\n\n"
        "反例：用户问“是不是在跑步”，不要回答活动半径、日均距离、POI 和建筑面积，除非用户追问这些。\n"
        "反例：用户问“是不是学生”，不要罗列活动半径、日均距离、规律性评分；"
        "要回答“不能确定是不是学生，但轨迹是否像校园场景”。\n"
        f"用户问题：{question}\n"
        f"question_intent：{json.dumps(question_intent, ensure_ascii=False)}\n"
        f"conversation_history：{json.dumps(history, ensure_ascii=False)}\n"
        f"count_rules：{count_rules}\n"
        f"exact_poi_names：{json.dumps(exact_pois, ensure_ascii=False)}\n"
        f"location_phrases：{json.dumps(location_phrases, ensure_ascii=False)}\n"
        f"motion_state：{json.dumps(motion_state, ensure_ascii=False)}\n"
        f"画像 JSON：{json.dumps(profile, ensure_ascii=False)}\n"
        f"可引用证据：{json.dumps(refs, ensure_ascii=False)}"
    )

    answer = await call_llm(
        # 第一个参数传入的是豆包 Ark 的完整提示词。
        prompt,
        provider=provider,
        # 如果最终选择 Ollama，则不会用上面的长 prompt，而是用这个短提示词。
        ollama_prompt=ollama_question_prompt(profile, question, refs, history),
    )

    if answer:
        return answer, refs

    return (
        "当前本地开源模型不可用，已使用结构化画像生成简要回答："
        f"{fallback_answer(profile, question)}",
        refs,
    )
