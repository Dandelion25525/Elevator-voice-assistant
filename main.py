import time

import audio_io
from actions import apply_and_generate_diff_reply, is_control_intent
from config import (
    FILLER_UTTERANCES,
    SAMPLE_RATE,
    WAKE_STATE_ASLEEP,
    WAKE_STATE_AWAKE,
    WAKE_STATE_WAIT_2S,
    WAKE_STATE_WAIT_5S,
    WAKE_WORDS,
)
from intent import extract_intent, load_fixed_intents
from models import init_kws, init_llm, init_stt_offline, init_tts


def _is_filler_utterance(text):
    clean_text = text.replace(" ", "").strip()
    return bool(clean_text) and all(char in FILLER_UTTERANCES for char in clean_text)


def process_command(llm, tts, text, fixed_intents):
    # 所有识别后的文本都先走这个路由函数，再决定是退出、固定回复还是电梯控制。
    command_start = time.perf_counter()
    print(f"\n⚙️ 接收到语音文本: {text}")

    if _is_filler_utterance(text):
        print("👉 [填充词，忽略并继续等待指令]")
        print(f"⏱️ [耗时] 填充词处理: {(time.perf_counter() - command_start) * 1000:.1f} ms")
        return WAKE_STATE_AWAKE

    intent_start = time.perf_counter()
    result = extract_intent(llm, text, fixed_intents)
    print(f"⏱️ [耗时] 意图识别总计: {(time.perf_counter() - intent_start) * 1000:.1f} ms")
    kind = result.get("kind")

    if kind == "exit":
        print("🛑 [判定为：主动退出]")
        audio_io.speak(tts, result.get("reply") or "好的，有需要再叫我。")
        print(f"⏱️ [耗时] 文本接收到播报结束总计: {(time.perf_counter() - command_start) * 1000:.1f} ms")
        return WAKE_STATE_ASLEEP

    if kind == "fixed_reply":
        print("📌 [判定为：固定回复]")
        audio_io.speak(tts, result.get("reply") or "好的。")
        print(f"⏱️ [耗时] 文本接收到播报结束总计: {(time.perf_counter() - command_start) * 1000:.1f} ms")
        return WAKE_STATE_AWAKE

    intent = result.get("intent")
    if is_control_intent(intent):
        print("🤖 [判定为：电梯指令模式]...")
        reply_start = time.perf_counter()
        reply_text = apply_and_generate_diff_reply(intent)
        print(f"⏱️ [耗时] 回复生成: {(time.perf_counter() - reply_start) * 1000:.1f} ms")
        if reply_text:
            audio_io.speak(tts, reply_text)
        print(f"⏱️ [耗时] 文本接收到播报结束总计: {(time.perf_counter() - command_start) * 1000:.1f} ms")
        return WAKE_STATE_AWAKE

    print("👉 [无电梯控制意图，已关闭闲聊模式]")
    if len(text) >= 3:
        audio_io.speak(tts, "抱歉，没识别到电梯指令。")
        print(f"⏱️ [耗时] 文本接收到播报结束总计: {(time.perf_counter() - command_start) * 1000:.1f} ms")
        return WAKE_STATE_ASLEEP

    audio_io.speak(tts, "我在听，您请说。")
    print(f"⏱️ [耗时] 文本接收到播报结束总计: {(time.perf_counter() - command_start) * 1000:.1f} ms")
    return WAKE_STATE_AWAKE


def _strip_wake_words(text):
    # 先把唤醒词删掉，避免把“小威小威去五楼”原样丢给意图识别。
    cmd_text = text
    for wake_word in WAKE_WORDS:
        cmd_text = cmd_text.replace(wake_word, "")
    return cmd_text


def main():
    # 启动顺序集中在这里，后续如果替换模型或增加硬件初始化，也在这里扩展。
    print("=" * 50)
    audio_io.configure_audio_device()
    fixed_intents = load_fixed_intents()
    tts = init_tts()
    kws_spotter = init_kws()
    stt_offline = init_stt_offline()
    llm = init_llm()

    print("=" * 50)
    print("🚀 【Dian_Ti 模块化版】小威管家启动！")
    audio_io.speak(tts, "电梯助手已就绪。")

    wake_state = WAKE_STATE_ASLEEP

    try:
        while True:
            if audio_io.is_speaking:
                time.sleep(0.1)
                continue

            if wake_state == WAKE_STATE_ASLEEP:
                if audio_io.wait_for_wake_word(kws_spotter):
                    wake_state = WAKE_STATE_WAIT_5S
                continue

            audio_array = audio_io.listen_and_record(wake_state)

            if audio_array is None:
                if wake_state == WAKE_STATE_WAIT_5S:
                    audio_io.speak(tts, "你好，我在呢，请发出指令。")
                    wake_state = WAKE_STATE_WAIT_2S
                elif wake_state == WAKE_STATE_WAIT_2S:
                    audio_io.speak(tts, "没有听到指令，我先去休息啦。")
                    wake_state = WAKE_STATE_ASLEEP
                elif wake_state == WAKE_STATE_AWAKE:
                    print("\n💤 长时间未接收指令，自动进入休眠模式。")
                    wake_state = WAKE_STATE_ASLEEP
                continue

            stt_start = time.perf_counter()
            stream = stt_offline.create_stream()
            stream.accept_waveform(SAMPLE_RATE, audio_array)
            stt_offline.decode_stream(stream)
            text = stream.result.text.replace(" ", "").strip()
            print(f"\n⏱️ [耗时] STT 解码: {(time.perf_counter() - stt_start) * 1000:.1f} ms")
            print(f"⏱️ [信息] STT 输入音频: {len(audio_array) / SAMPLE_RATE:.2f} 秒")

            if not text:
                continue
            print(f"\n✅ 听到: {text}")

            has_wake_word = any(wake_word in text for wake_word in WAKE_WORDS)

            if has_wake_word:
                cmd_text = _strip_wake_words(text)

                if len(cmd_text) >= 2:
                    wake_state = process_command(llm, tts, cmd_text, fixed_intents)
                else:
                    # 只听到“小威小威”时，不立刻结束，而是进入专门的等待状态。
                    # 这个状态会使用 config.py 里的 WAKE_STATE_WAIT_5S 超时参数。
                    wake_state = WAKE_STATE_WAIT_5S
            elif wake_state != WAKE_STATE_ASLEEP:
                wake_state = process_command(llm, tts, text, fixed_intents)
            else:
                print("👉 (未唤醒，已忽略)")

    except KeyboardInterrupt:
        print("\n\n🛑 助手安全退出。")


if __name__ == "__main__":
    main()
