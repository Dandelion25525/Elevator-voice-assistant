import re
import time

import numpy as np
import sounddevice as sd

from config import (
    AUDIO_BLOCKSIZE,
    AUDIO_DEVICE,
    AUDIO_LATENCY,
    CHUNK_SIZE,
    KWS_CHUNK_SECONDS,
    SAMPLE_RATE,
    SILENCE_DURATION,
    SILENCE_THRESHOLD,
    TTS_ORIG_SAMPLE_RATE,
    TTS_RESAMPLE_ENABLED,
    TTS_SENTENCE_SILENCE,
    TTS_SID,
    TTS_SPEED,
    TTS_TARGET_SAMPLE_RATE,
    WAIT_PROMPTS,
    WAIT_TIMEOUTS,
    WAKE_STATE_ASLEEP,
)


# 用来防止程序播放语音时又把自己的声音录进去。
is_speaking = False


def configure_audio_device():
    # 统一在启动时设置声卡参数，避免运行中到处分散修改。
    sd.default.device = AUDIO_DEVICE
    sd.default.latency = AUDIO_LATENCY
    sd.default.blocksize = AUDIO_BLOCKSIZE


def _number_to_chinese(match):
    # TTS 直接读数字会比较生硬，所以在播报前先转成中文数字。
    num_str = match.group(0)
    is_negative = num_str.startswith("-")
    if is_negative:
        num_str = num_str[1:]

    num = int(num_str)
    cn_map = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]

    if num < 10:
        result = cn_map[num]
    elif num < 20:
        result = "十" + (cn_map[num % 10] if num % 10 != 0 else "")
    elif num < 100:
        result = cn_map[num // 10] + "十" + (cn_map[num % 10] if num % 10 != 0 else "")
    else:
        result = "".join(cn_map[int(d)] for d in num_str)

    return ("负" if is_negative else "") + result


def _resample_audio(samples, source_sample_rate, target_sample_rate):
    if source_sample_rate == target_sample_rate:
        return samples

    orig_len = len(samples)
    new_len = int(orig_len * target_sample_rate / source_sample_rate)
    return np.interp(
        np.linspace(0, 1, new_len),
        np.linspace(0, 1, orig_len),
        samples,
    ).astype(np.float32)


def speak(tts, text):
    global is_speaking
    if not text:
        return

    speak_start = time.perf_counter()
    is_speaking = True
    preprocess_start = time.perf_counter()
    speak_text = re.sub(r"-?\d+", _number_to_chinese, text)
    print(f"⏱️ [耗时] TTS 文本预处理: {(time.perf_counter() - preprocess_start) * 1000:.1f} ms")

    print(f"\n🔊 打印文本: '{text}'")
    print(f"🗣️ 实际合成: '{speak_text}'")

    # 只按句末标点切分，避免逗号造成多次合成和多段等待。
    sentences = re.split(r"[。！？]", speak_text)
    sentences = [sentence.strip() for sentence in sentences if sentence.strip()]

    try:
        for sentence in sentences:
            generate_start = time.perf_counter()
            audio = tts.generate(sentence, sid=TTS_SID, speed=TTS_SPEED)
            print(f"⏱️ [耗时] TTS generate 合成: {(time.perf_counter() - generate_start) * 1000:.1f} ms")

            samples = np.array(audio.samples, dtype=np.float32)
            playback_sample_rate = getattr(audio, "sample_rate", TTS_ORIG_SAMPLE_RATE)

            resample_start = time.perf_counter()
            if TTS_RESAMPLE_ENABLED:
                samples = _resample_audio(samples, playback_sample_rate, TTS_TARGET_SAMPLE_RATE)
                playback_sample_rate = TTS_TARGET_SAMPLE_RATE
            print(f"⏱️ [耗时] 音频重采样: {(time.perf_counter() - resample_start) * 1000:.1f} ms")

            play_start = time.perf_counter()
            try:
                sd.play(samples, samplerate=playback_sample_rate)
            except sd.PortAudioError as exc:
                if playback_sample_rate == TTS_TARGET_SAMPLE_RATE:
                    raise
                print(f"⚠️ 原始采样率 {playback_sample_rate}Hz 播放失败，自动回退到 {TTS_TARGET_SAMPLE_RATE}Hz: {exc}")
                fallback_resample_start = time.perf_counter()
                samples = _resample_audio(samples, playback_sample_rate, TTS_TARGET_SAMPLE_RATE)
                playback_sample_rate = TTS_TARGET_SAMPLE_RATE
                print(f"⏱️ [耗时] 回退重采样: {(time.perf_counter() - fallback_resample_start) * 1000:.1f} ms")
                sd.play(samples, samplerate=playback_sample_rate)
            sd.wait()
            print(f"⏱️ [耗时] 播放完成: {(time.perf_counter() - play_start) * 1000:.1f} ms")

            if TTS_SENTENCE_SILENCE > 0:
                silence_samples = np.zeros(int(playback_sample_rate * TTS_SENTENCE_SILENCE), dtype=np.float32)
                sd.play(silence_samples, samplerate=playback_sample_rate)
                sd.wait()
    finally:
        is_speaking = False
        print(f"⏱️ [耗时] TTS 合成与播放: {(time.perf_counter() - speak_start) * 1000:.1f} ms")


def wait_for_wake_word(spotter):
    # 休眠态只跑 KWS，小块实时检测唤醒词，不再等整句 STT。
    print(f"\r{WAIT_PROMPTS[WAKE_STATE_ASLEEP]} ", end="", flush=True)
    stream = spotter.create_stream()
    chunk_size = int(SAMPLE_RATE * KWS_CHUNK_SECONDS)
    start_time = time.perf_counter()

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32") as audio_stream:
        while True:
            data, overflow = audio_stream.read(chunk_size)
            stream.accept_waveform(SAMPLE_RATE, data.flatten())

            while spotter.is_ready(stream):
                spotter.decode_stream(stream)

            result = spotter.get_result(stream)
            if result:
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                print(f"\n🔥 [KWS 唤醒命中]: {result}")
                print(f"⏱️ [耗时] KWS 等待到唤醒: {elapsed_ms:.1f} ms")
                spotter.reset_stream(stream)
                return True


def listen_and_record(wake_state=WAKE_STATE_ASLEEP):
    # 这个函数同时负责两件事：
    # 1. 在不同唤醒状态下等待用户开口。
    # 2. 一旦检测到用户已经开始说话，就持续录到静音结束为止。
    audio_data = []
    is_recording = False
    silence_frames = 0

    wait_timeout = WAIT_TIMEOUTS.get(wake_state)
    prompt_str = WAIT_PROMPTS.get(wake_state, WAIT_PROMPTS[WAKE_STATE_ASLEEP])

    print(f"\r{prompt_str} ", end="", flush=True)
    start_time = time.time()
    perf_start = time.perf_counter()

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32") as stream:
        while True:
            data, overflow = stream.read(CHUNK_SIZE)
            data = np.clip(data * 2.0, -1.0, 1.0)
            rms = np.sqrt(np.mean(data**2))

            if rms > SILENCE_THRESHOLD:
                # 一旦音量超过阈值，就说明用户开始说话了，转入正式录音。
                if not is_recording:
                    is_recording = True
                    print("\r⏺️ 录音中...                     ", end="", flush=True)
                audio_data.append(data.copy())
                silence_frames = 0
            elif is_recording:
                # 用户已经开口后，再根据尾部静音长度决定什么时候截断。
                audio_data.append(data.copy())
                silence_frames += 1
                if silence_frames > (SAMPLE_RATE / CHUNK_SIZE) * SILENCE_DURATION:
                    break
            else:
                # 用户还没开始说话时，只看等待超时，不直接录空白音频。
                if wait_timeout is not None and (time.time() - start_time) > wait_timeout:
                    return None

    print("\r🔄 识别中...                     ", end="", flush=True)
    audio = np.concatenate(audio_data).flatten()
    print(f"\n⏱️ [耗时] 录音等待与截断: {(time.perf_counter() - perf_start) * 1000:.1f} ms")
    print(f"⏱️ [信息] 录音音频长度: {len(audio) / SAMPLE_RATE:.2f} 秒")
    return audio
