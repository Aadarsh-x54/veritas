"""Text-generation backends shared by the synthetic-data generator and the explainer check.

* ``ollama``       - a local Ollama server (default in production)
* ``transformers`` - a Hugging Face model run in-process (no server needed)

Both expose ``generate(prompt, system=None, temperature=0.0, max_new_tokens=400, json_mode=False) -> str``.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request


class OllamaBackend:
    def __init__(self, model: str, host: str | None = None, timeout: int = 180):
        self.model, self.timeout = model, timeout
        self.host = host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.name = f"ollama:{model}"

    def check(self):
        urllib.request.urlopen(f"{self.host}/api/tags", timeout=5)

    def generate(self, prompt, system=None, temperature=0.0, max_new_tokens=400, json_mode=False):
        body = {"model": self.model, "prompt": prompt, "stream": False,
                "options": {"temperature": temperature, "num_predict": max_new_tokens}}
        if system:
            body["system"] = system
        if json_mode:
            body["format"] = "json"
        req = urllib.request.Request(f"{self.host}/api/generate", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())["response"].strip()


class TransformersBackend:
    def __init__(self, model: str, adapter: str | None = None, dtype: str = "auto"):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        torch.set_num_threads(max(1, os.cpu_count() or 1))
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(adapter or model)
        # "auto": bfloat16 for models above ~1B parameters (halves memory on small machines), else float32
        if dtype == "auto":
            dtype = "bfloat16" if any(x in model.lower() for x in ("1.5b", "1.7b", "3b", "7b", "8b")) else "float32"
        self.model = AutoModelForCausalLM.from_pretrained(model, dtype=getattr(torch, dtype), low_cpu_mem_usage=True)
        if adapter:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter)
        self.model.eval()
        self.name = f"transformers:{model}" + (f"+{os.path.basename(adapter.rstrip('/'))}" if adapter else "")

    def check(self):
        return True

    def generate(self, prompt, system=None, temperature=0.0, max_new_tokens=400, json_mode=False):
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        text = self.tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
        enc = self.tok(text, return_tensors="pt")
        kwargs = {"max_new_tokens": max_new_tokens, "pad_token_id": self.tok.eos_token_id}
        if temperature > 0:
            kwargs.update(do_sample=True, temperature=temperature, top_p=0.95)
        else:
            kwargs.update(do_sample=False)
        with self.torch.inference_mode():
            out = self.model.generate(**enc, **kwargs)
        reply = self.tok.decode(out[0, enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        if json_mode:
            m = re.search(r"\{.*\}", reply, re.S)
            reply = m.group(0) if m else reply
        return reply


def make_backend(kind: str, model: str, adapter: str | None = None, dtype: str = "auto"):
    if kind == "ollama":
        return OllamaBackend(model)
    if kind == "transformers":
        return TransformersBackend(model, adapter, dtype)
    raise ValueError(f"unknown backend {kind}")
