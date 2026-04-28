import json


# 这里保存当前电梯状态，后面如果接硬件状态回传，也可以从这里替换来源。
global_elevator_state = {
    "target_floors": [],
    "light_status": "dim",
    "fan_status": "off",
}


def is_control_intent(intent):
    # 只要任一控制字段发生变化，就认为这是一条有效电梯指令。
    if not intent:
        return False

    return (
        bool(intent.get("target_floors"))
        or intent.get("light_status") != "unchanged"
        or intent.get("fan_status") != "unchanged"
        or intent.get("door_action") != "unchanged"
        or bool(intent.get("is_emergency"))
    )


def apply_and_generate_diff_reply(intent):
    global global_elevator_state
    if not intent:
        return "抱歉，没听清指令。"

    # 一边更新内部状态，一边生成一段自然的播报回复。
    reply_parts = []

    req_door = intent.get("door_action")
    if req_door == "open":
        reply_parts.append("门已打开")
    elif req_door == "close":
        reply_parts.append("正在关门")

    if intent.get("target_floors"):
        for floor in intent["target_floors"]:
            if floor in global_elevator_state["target_floors"]:
                reply_parts.append(f"{floor}楼已添加")
            else:
                global_elevator_state["target_floors"].append(floor)
                reply_parts.append(f"已添加{floor}楼")
        global_elevator_state["target_floors"].sort()

    req_light = intent.get("light_status")
    if req_light in ["bright", "dim"]:
        if req_light == global_elevator_state["light_status"]:
            status_str = "打开" if req_light == "bright" else "调暗"
            reply_parts.append(f"灯光已{status_str}")
        else:
            action_str = "打开" if req_light == "bright" else "调暗"
            global_elevator_state["light_status"] = req_light
            reply_parts.append(f"灯光已{action_str}")

    req_fan = intent.get("fan_status")
    if req_fan in ["on", "off"]:
        if req_fan == global_elevator_state["fan_status"]:
            status_str = "打开" if req_fan == "on" else "关闭"
            reply_parts.append(f"风扇已{status_str}")
        else:
            action_str = "打开" if req_fan == "on" else "关闭"
            global_elevator_state["fan_status"] = req_fan
            reply_parts.append(f"风扇已{action_str}")

    if intent.get("is_emergency"):
        reply_parts.append("正在呼叫物业")

    print("\n" + "=" * 45)
    print("🗂️ [Debug] 当前全局 JSON 词条状态:")
    print(json.dumps(global_elevator_state, indent=4, ensure_ascii=False))
    print("=" * 45 + "\n")

    if not reply_parts:
        return "抱歉，没识别到电梯指令。"
    return "，".join(reply_parts) + "。"
