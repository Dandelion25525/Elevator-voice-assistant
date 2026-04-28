import os

import sherpa_onnx
from llama_cpp import Llama

from config import (
    KWS_MODEL_DIR,
    KWS_THREADS,
    LLM_CONTEXT_SIZE,
    LLM_MODEL_PATH,
    LLM_THREADS,
    MODEL_THREADS,
    STT_MODEL_DIR,
    TTS_MODEL_DIR,
)


def init_tts():
    # 初始化离线语音合成模型。
    print("⏳ [1/4] 加载 极速版 TTS (Piper Huayan)...")

    vits_kwargs = {
        "model": os.path.join(TTS_MODEL_DIR, "zh_CN-huayan-medium.onnx"),
        "tokens": os.path.join(TTS_MODEL_DIR, "tokens.txt"),
        "data_dir": os.path.join(TTS_MODEL_DIR, "espeak-ng-data"),
    }
    vits_config = sherpa_onnx.OfflineTtsVitsModelConfig(**vits_kwargs)
    tts_config = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(vits=vits_config, num_threads=MODEL_THREADS),
        max_num_sentences=1,
    )
    return sherpa_onnx.OfflineTts(tts_config)


def init_kws():
    # 初始化流式关键词唤醒模型，只在休眠态监听“小威”。
    print("⏳ [2/4] 加载 KWS 极速唤醒引擎...")
    return sherpa_onnx.KeywordSpotter(
        tokens=os.path.join(KWS_MODEL_DIR, "tokens.txt"),
        encoder=os.path.join(KWS_MODEL_DIR, "encoder-epoch-12-avg-2-chunk-16-left-64.onnx"),
        decoder=os.path.join(KWS_MODEL_DIR, "decoder-epoch-12-avg-2-chunk-16-left-64.onnx"),
        joiner=os.path.join(KWS_MODEL_DIR, "joiner-epoch-12-avg-2-chunk-16-left-64.onnx"),
        keywords_file=os.path.join(KWS_MODEL_DIR, "keywords.txt"),
        num_threads=KWS_THREADS,
        sample_rate=16000,
        feature_dim=80,
    )


def init_stt_offline():
    # 初始化离线语音识别模型。
    print("⏳ [3/4] 加载 STT 阿里 Paraformer-Large...")
    return sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=os.path.join(STT_MODEL_DIR, "model.int8.onnx"),
        tokens=os.path.join(STT_MODEL_DIR, "tokens.txt"),
        num_threads=MODEL_THREADS,
        sample_rate=16000,
        feature_dim=80,
    )


def init_llm():
    # 初始化本地小模型，用于自然语言电梯指令归一化。
    print("⏳ [4/4] 加载 LLM 大脑...")
    return Llama(
        model_path=LLM_MODEL_PATH,
        n_ctx=LLM_CONTEXT_SIZE,
        n_threads=LLM_THREADS,
        verbose=False,
    )
