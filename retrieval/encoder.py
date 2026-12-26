"""Small Chinese BGE encoder. Load fixed ONNX assets locally; only setup downloads."""
from __future__ import annotations

import argparse
import os
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / '.model'
REVISION = '75c43b069aac4d136ba6bc1122f995fedcfd2781'
ORIGIN = f'https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/{REVISION}'
RERANK_REV = '280bcc27a84e0b898c251e06fddb25171bd9b101'
RERANK_ORIGIN = f'https://huggingface.co/Xenova/bge-reranker-base/resolve/{RERANK_REV}'
ASSETS = {
    'tokenizer.json': (f'{ORIGIN}/tokenizer.json', 439125),
    'model_quantized.onnx': (f'{ORIGIN}/onnx/model_quantized.onnx', 24010842),
    'rerank.json': (f'{RERANK_ORIGIN}/tokenizer.json', 17098079),
    'rerank.onnx': (f'{RERANK_ORIGIN}/onnx/model_quantized.onnx', 279301077),
}
INSTRUCTION = '为这个句子生成表示以用于检索相关文章：'


def prepare() -> None:
    """Only publish complete files, even if two setup processes overlap."""
    MODEL.mkdir(exist_ok=True)
    for filename, (url, size) in ASSETS.items():
        target = MODEL / filename
        if target.is_file() and target.stat().st_size == size:
            continue
        print('下载公开模型文件', filename, flush=True)
        with tempfile.NamedTemporaryFile(dir=MODEL, delete=False) as temp:
            partial = Path(temp.name)
        try:
            with urllib.request.urlopen(url, timeout=80) as response, partial.open('wb') as out:
                while block := response.read(1024 * 1024):
                    out.write(block)
            if partial.stat().st_size != size:
                raise OSError(f'文件 {filename} 下载不完整，请重新运行准备命令。')
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)


class LocalModel:
    def __init__(self, tokenizer_name, model_name):
        if not all((MODEL / name).is_file() for name in (tokenizer_name, model_name)):
            raise RuntimeError('请先执行 python -m retrieval.encoder --prepare')
        self.tokenizer = Tokenizer.from_file(str(MODEL / tokenizer_name))
        self.tokenizer.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = min(os.cpu_count() or 1, 4)
        self.session = ort.InferenceSession(str(MODEL / model_name), options,
                                            providers=['CPUExecutionProvider'])
        self.inputs = [i.name for i in self.session.get_inputs()]

    def infer(self, tokens):
        inputs = {'input_ids': tokens.ids, 'attention_mask': tokens.attention_mask,
                  'token_type_ids': tokens.type_ids}
        feeds = {name: np.asarray([inputs[name]], dtype=np.int64) for name in self.inputs}
        return self.session.run(None, feeds)[0]


class Encoder(LocalModel):
    def __init__(self):
        super().__init__('tokenizer.json', 'model_quantized.onnx')

    def encode(self, texts: list[str], *, query=False) -> np.ndarray:
        # Per-text execution keeps dynamic quantization independent of other batch items.
        vectors = []
        for text in texts:
            tokens = self.tokenizer.encode((INSTRUCTION if query else '') + text)
            hidden = self.infer(tokens)
            cls = hidden[0, 0, :]
            vectors.append(cls / np.linalg.norm(cls))
        return np.stack(vectors)


class Reranker(LocalModel):
    def __init__(self):
        super().__init__('rerank.json', 'rerank.onnx')

    def logits(self, query, texts):
        return np.array([float(self.infer(self.tokenizer.encode(query, text))[0, 0]) for text in texts])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    args = parser.parse_args()
    if args.prepare:
        prepare()
    encoder = Encoder()
    v = encoder.encode(['控制系统阶跃响应', '二阶系统的超调量', '导入学习笔记'])
    print('BGE · CPU', v.shape, '余弦相似度', (v[0] @ v.T).round(4))
    print('重排模型 · CPU', Reranker().logits('如何备份进度？', ['导出进度为 JSON', '控制系统仿真']).round(3))
