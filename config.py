import os


# 目录定位统一放在这里，其他模块直接引用，避免每个文件重复拼路径。
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(PACKAGE_DIR)
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)

# 模型与配置文件路径。
TTS_MODEL_DIR = os.path.join(PROJECT_ROOT, "models", "tts", "vits-piper-zh_CN-huayan-medium")
STT_MODEL_DIR = os.path.join(PROJECT_ROOT, "models", "stt", "sherpa-onnx-paraformer-zh-2023-09-14")
KWS_MODEL_DIR = os.path.join(PROJECT_ROOT, "models", "kws", "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01")
LLM_MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "llm", "qwen2.5-0.5b-instruct-q8_0.gguf")
FIXED_INTENTS_PATH = os.path.join(PACKAGE_DIR, "fixed_intents.json")

# ================= 开发者可调参数 =================
# 下面这一段是你后续最常修改的参数区域。
# 如果你想微调硬件响应速度、等待时间、说话速度，优先改这里。

# 麦克风 / 声卡设备号。换设备时通常只需要改这个。
AUDIO_DEVICE = 0
AUDIO_LATENCY = "high"
AUDIO_BLOCKSIZE = 2048

# 录音与静音判定参数。
# `SILENCE_THRESHOLD`:
# 音量低于这个值时，会被认为进入“静音/停顿”区间。
# 如果环境底噪比较大，可以适当调高。
#
# `SILENCE_DURATION`:
# 这是“已经开始说话之后，允许用户停顿多久还不截断”的关键参数。
# 比如你一句话中间会思考一下、换气一下，就把这里调大。
# 当前值越大，系统越愿意等你把一句话说完整，但响应也会稍慢一点。
SAMPLE_RATE = 16000
CHUNK_SIZE = 1024
SILENCE_THRESHOLD = 0.07
SILENCE_DURATION = 0.8

# TTS 播放参数。
TTS_ORIG_SAMPLE_RATE = 22050
TTS_TARGET_SAMPLE_RATE = 16000
TTS_SPEED = 0.9
TTS_SID = 0
TTS_SENTENCE_SILENCE = 0.05
TTS_RESAMPLE_ENABLED = True

# 休眠态实时唤醒参数。KWS 每次只处理很短一段音频，所以“小威小威”会更快被捕获。
KWS_CHUNK_SECONDS = 0.1

# 模型线程参数。
LLM_CONTEXT_SIZE = 512
LLM_THREADS = 4
MODEL_THREADS = 4
KWS_THREADS = 1

# 唤醒词同音词表。STT 容易把“小威”识别成这些字，所以一起兼容。
WAKE_WORDS = [
    "小威",
    "小微",
    "小伟",
    "小维",
    "小围",
    "小薇",
    "小唯",
    "小味",
    "小韦",
    "小危",
]

# 这些是常见语气词/填充词，不是电梯指令。命中后保持唤醒，不调用 LLM，也不播报。
FILLER_UTTERANCES = ["嗯", "呃", "啊", "哦", "额", "唔", "诶"]

WAKE_STATE_ASLEEP = "ASLEEP"
WAKE_STATE_WAIT_5S = "WAIT_5S"
WAKE_STATE_WAIT_2S = "WAIT_2S"
WAKE_STATE_AWAKE = "AWAKE"

# 这里控制不同状态下，系统愿意等用户多久再认为“你暂时没说话”。
# 重点：
# 1. `WAKE_STATE_WAIT_5S` 对应“你刚说了小威小威，但后面还没开始下指令”。
#    如果你希望唤醒后多给自己一点思考时间，就把这里调大，比如改成 5.0 或 6.0。
# 2. `WAKE_STATE_WAIT_2S` 是第一次提醒后，再给你的最后一次等待时间。
# 3. `WAKE_STATE_AWAKE` 是已经进入连续对话后，每轮指令之间的等待时间。
WAIT_TIMEOUTS = {
    WAKE_STATE_WAIT_5S: 5.0,
    WAKE_STATE_WAIT_2S: 3.0,
    WAKE_STATE_AWAKE: 3.0,
}

# 终端提示文字。只影响显示，不影响功能。
WAIT_PROMPTS = {
    WAKE_STATE_WAIT_5S: "⏳ 唤醒成功，等待指令 (5秒)...",
    WAKE_STATE_WAIT_2S: "⏳ 最后等待 (3秒)...",
    WAKE_STATE_AWAKE: "💡 监听中...",
    WAKE_STATE_ASLEEP: "💤 休眠 (呼叫'小威'唤醒)",
}
