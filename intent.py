import json
import re
import time

from config import FIXED_INTENTS_PATH


# 配置文件读不到时，至少保留一套基础退出词，保证系统还能安全收口。
DEFAULT_FIXED_INTENTS = [
    {
        "name": "exit",
        "type": "exit",
        "patterns": ["聊到这吧", "闭嘴吧", "不用了", "再见", "退下吧"],
        "reply": "好的，有需要再叫我。",
    }
]


def empty_control_intent():
    # 统一返回“空控制意图”结构，避免各处自己拼字典。
    return {
        "target_floors": [],
        "light_status": "unchanged",
        "fan_status": "unchanged",
        "door_action": "unchanged",
        "is_emergency": False,
    }


def load_fixed_intents(path=FIXED_INTENTS_PATH):
    # 固定意图给开发者手工维护，所以这里做宽松校验，尽量不中断主流程。
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"⚠️ 固定意图配置读取失败，使用内置退出词: {exc}")
        return DEFAULT_FIXED_INTENTS

    if not isinstance(data, list):
        print("⚠️ 固定意图配置必须是列表，使用内置退出词。")
        return DEFAULT_FIXED_INTENTS

    valid_items = []
    for item in data:
        if not isinstance(item, dict):
            continue
        if item.get("type") not in {"fixed_reply", "exit"}:
            continue
        if not isinstance(item.get("patterns"), list):
            continue
        valid_items.append(item)

    if not valid_items:
        print("⚠️ 固定意图配置为空或无有效项，使用内置退出词。")
        return DEFAULT_FIXED_INTENTS

    has_exit = any(item.get("type") == "exit" for item in valid_items)
    if not has_exit:
        valid_items.extend(DEFAULT_FIXED_INTENTS)

    return valid_items


def match_fixed_intent(user_text, fixed_intents):
    # 先命中固定意图，能避免“谢谢”“闭嘴吧”这类短句还走一遍 LLM。
    normalized_user_text = user_text.replace(" ", "").strip()
    if not normalized_user_text:
        return None

    # 退出类意图优先级更高，避免“好的我们聊到这吧”被“好的”提前吞掉。
    ordered_intents = sorted(fixed_intents, key=lambda item: 0 if item.get("type") == "exit" else 1)
    for item in ordered_intents:
        for pattern in item.get("patterns", []):
            normalized_pattern = str(pattern).replace(" ", "").strip()
            if not normalized_pattern:
                continue
            # 太短的固定回复词只做整句匹配，降低误判。
            if item.get("type") == "fixed_reply" and len(normalized_pattern) <= 2:
                is_match = normalized_pattern == normalized_user_text
            else:
                is_match = normalized_pattern in normalized_user_text
            if is_match:
                return {
                    "kind": item.get("type"),
                    "name": item.get("name", ""),
                    "reply": item.get("reply", ""),
                }
    return None


def _has_control_intent(intent):
    return (
        bool(intent.get("target_floors"))
        or intent.get("light_status") != "unchanged"
        or intent.get("fan_status") != "unchanged"
        or intent.get("door_action") != "unchanged"
        or bool(intent.get("is_emergency"))
    )


def _normalize_floor_text(normalized_text):
    # 把中文楼层统一成阿拉伯数字，方便后面的正则提取。
    cn_to_an = {
        "二十": "20",
        "十一": "11",
        "十二": "12",
        "十三": "13",
        "十四": "14",
        "十五": "15",
        "十六": "16",
        "十七": "17",
        "十八": "18",
        "十九": "19",
        "负一": "-1",
        "负二": "-2",
        "负三": "-3",
        "地下一层": "-1",
        "地下二层": "-2",
        "地下一": "-1",
        "地下二": "-2",
        "一": "1",
        "二": "2",
        "两": "2",
        "三": "3",
        "四": "4",
        "五": "5",
        "六": "6",
        "七": "7",
        "八": "8",
        "九": "9",
        "十": "10",
    }

    for cn, an in cn_to_an.items():
        normalized_text = normalized_text.replace(cn, an)
    return normalized_text


def _contains_any(text, keywords):
    return any(keyword in text for keyword in keywords)


def _find_last_action(text, action_keywords):
    last_action = "unchanged"
    last_index = -1

    for action, keywords in action_keywords.items():
        for keyword in keywords:
            index = text.rfind(keyword)
            if index > last_index:
                last_action = action
                last_index = index

    return last_action


def extract_rule_control_intent(user_text):
    # 本地规则只解析明确控制词，复杂语义仍交给 LLM 兜底。
    normalized_text = _normalize_floor_text(user_text.replace(" ", "").strip())
    intent = empty_control_intent()

    floors = re.findall(r"-?\d+(?=楼|层)", normalized_text)
    if floors:
        intent["target_floors"] = sorted(set(int(floor) for floor in floors))

    door_action = _find_last_action(
        normalized_text,
        {
            "open": ["开门", "打开门", "门打开", "保持开门", "门开一下"],
            "close": ["关门", "关闭门", "门关上", "把门关上", "门关一下"],
        },
    )
    if door_action != "unchanged":
        intent["door_action"] = door_action

    light_action = _find_last_action(
        normalized_text,
        {
            "bright": ["开灯", "打开灯", "灯打开", "打开灯光", "灯光打开", "调亮灯光", "把灯调亮", "灯调亮"],
            "dim": ["关灯", "关闭灯", "灯关掉", "关闭灯光", "灯光关掉", "调暗灯光", "把灯调暗", "灯调暗"],
        },
    )
    if light_action != "unchanged":
        intent["light_status"] = light_action

    fan_action = _find_last_action(
        normalized_text,
        {
            "on": ["开风扇", "打开风扇", "风扇打开"],
            "off": ["关风扇", "关闭风扇", "风扇关掉", "把风扇关掉"],
        },
    )
    if fan_action != "unchanged":
        intent["fan_status"] = fan_action

    if _contains_any(normalized_text, ["报警", "呼救", "救命"]):
        intent["is_emergency"] = True

    return intent


def extract_control_intent(llm, user_text):
    # LLM 在这里不负责闲聊，只负责把自然语言压缩成标准控制短语。
    system_prompt = """你是一个电梯指令翻译器。请将用户的口语翻译成最简短的标准短语，用逗号隔开。绝对禁止输出其他废话！

【允许使用的标准短语】
去X楼 (X为数字，支持负数)
开门, 关门
开灯, 关灯
开风扇, 关风扇
报警
无

【重要规则】
如果用户说的是日常闲聊、提问、寒暄，或没有包含上述电梯控制指令，请严格只输出一个字：无

【严格示例】
用户：我要去五楼和二楼然后帮我把门打开然后打开灯光
翻译：去5楼, 去2楼, 开门, 开灯
用户：去负一楼，把风扇关掉
翻译：去-1楼, 关风扇
用户：你今天开心吗
翻译：无
"""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"用户：{user_text}\n翻译："},
    ]
    response = llm.create_chat_completion(messages=messages, max_tokens=50, temperature=0.0)
    normalized_text = response["choices"][0]["message"]["content"].strip()

    print(f"\n🧠 [LLM 语义翻译结果]: {normalized_text}")

    if normalized_text == "无":
        return empty_control_intent()

    normalized_text = _normalize_floor_text(normalized_text)
    intent = empty_control_intent()

    # 同时兼容“去5楼”和“5楼”这两种模型输出。
    floors = re.findall(r"去(-?\d+)楼", normalized_text) or re.findall(r"(-?\d+)楼", normalized_text)
    if floors:
        intent["target_floors"] = sorted(set(int(floor) for floor in floors))

    if "开灯" in normalized_text:
        intent["light_status"] = "bright"
    elif "关灯" in normalized_text:
        intent["light_status"] = "dim"

    if "开风扇" in normalized_text:
        intent["fan_status"] = "on"
    elif "关风扇" in normalized_text:
        intent["fan_status"] = "off"

    if "开门" in normalized_text:
        intent["door_action"] = "open"
    elif "关门" in normalized_text:
        intent["door_action"] = "close"

    if "报警" in normalized_text:
        intent["is_emergency"] = True

    return intent


def extract_intent(llm, user_text, fixed_intents):
    # 整体策略：固定意图优先，没命中再把电梯控制交给 LLM。
    fixed_start = time.perf_counter()
    fixed_match = match_fixed_intent(user_text, fixed_intents)
    print(f"⏱️ [耗时] 固定意图匹配: {(time.perf_counter() - fixed_start) * 1000:.1f} ms")
    if fixed_match:
        print(f"\n📌 [固定意图命中]: {fixed_match['name'] or fixed_match['kind']}")
        return fixed_match

    rule_start = time.perf_counter()
    rule_intent = extract_rule_control_intent(user_text)
    print(f"⏱️ [耗时] 规则电梯解析: {(time.perf_counter() - rule_start) * 1000:.1f} ms")
    if _has_control_intent(rule_intent):
        print("\n⚡ [规则电梯解析命中，跳过 LLM]")
        return {
            "kind": "control",
            "source": "rule",
            "intent": rule_intent,
        }

    llm_start = time.perf_counter()
    llm_intent = extract_control_intent(llm, user_text)
    print(f"⏱️ [耗时] LLM 意图解析: {(time.perf_counter() - llm_start) * 1000:.1f} ms")
    return {
        "kind": "control",
        "source": "llm",
        "intent": llm_intent,
    }
