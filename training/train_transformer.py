"""Fine-tune a small transformer (default: distilroberta-base) for scam vs genuine.

Class imbalance is handled twice: the majority (genuine) class can be downsampled with
--max-genuine, and the cross-entropy loss is weighted by inverse class frequency of the
training set actually used.

Runs on CPU (slow but fine with the defaults below) or a single consumer GPU.

Usage:
    python training/train_transformer.py                         # distilroberta-base
    python training/train_transformer.py --model nreimers/MiniLM-L6-H384-uncased
    python training/train_transformer.py --smoke                 # tiny random model, pipeline check
The model is saved to model/transformer/ and is picked up automatically by the backend.
Afterwards run training/fit_blend.py and training/evaluate.py.
"""
from __future__ import annotations

import argparse
import json
import os
import time

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

from common import MODEL, load_split


class TextDS(Dataset):
    def __init__(self, df: pd.DataFrame):
        self.texts, self.labels = df.text.tolist(), df.label.tolist()

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, i):
        return self.texts[i], self.labels[i]


def make_collate(tok, max_length):
    def collate(batch):
        texts, labels = zip(*batch)
        enc = tok(list(texts), truncation=True, max_length=max_length, padding=True, return_tensors="pt")
        enc["labels"] = torch.tensor(labels)
        return enc
    return collate


def evaluate(model, loader, device):
    model.eval()
    probs, labels = [], []
    with torch.inference_mode():
        for batch in loader:
            y = batch.pop("labels")
            logits = model(**{k: v.to(device) for k, v in batch.items()}).logits
            probs += torch.softmax(logits, -1)[:, 1].cpu().tolist()
            labels += y.tolist()
    return np.array(probs), np.array(labels)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="distilroberta-base")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--max-length", type=int, default=192)
    ap.add_argument("--max-genuine", type=int, default=4000, help="downsample genuine training rows (0 = all)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(MODEL / "transformer"))
    ap.add_argument("--smoke", action="store_true", help="tiny randomly initialised model on 300 rows")
    a = ap.parse_args()

    torch.manual_seed(a.seed)
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    device = "cuda" if torch.cuda.is_available() else "cpu"

    train, val = load_split("train"), load_split("val")
    if a.max_genuine and (train.label == 0).sum() > a.max_genuine:
        gen = train[train.label == 0]
        # keep every synthetic genuine row, sample the rest from EMSCAD
        syn = gen[gen.source != "emscad"]
        em = gen[gen.source == "emscad"].sample(max(0, a.max_genuine - len(syn)), random_state=a.seed)
        train = pd.concat([train[train.label == 1], syn, em]).sample(frac=1, random_state=a.seed)

    tok = AutoTokenizer.from_pretrained(a.model)
    if a.smoke:
        from transformers import AutoConfig
        cfg = AutoConfig.from_pretrained(a.model, num_labels=2)
        for k, v in dict(num_hidden_layers=2, hidden_size=64, num_attention_heads=2, intermediate_size=128).items():
            setattr(cfg, k, v)
        model = AutoModelForSequenceClassification.from_config(cfg)
        def per_label(df, n):
            return pd.concat([df[df.label == k].sample(min(n, int((df.label == k).sum())), random_state=a.seed)
                              for k in (0, 1)])
        train, val = per_label(train, 150), per_label(val, 50)
        a.epochs, a.max_length = 1, 64
    else:
        model = AutoModelForSequenceClassification.from_pretrained(a.model, num_labels=2)
    model.to(device)

    counts = np.bincount(train.label, minlength=2)
    weights = torch.tensor(len(train) / (2 * counts), dtype=torch.float, device=device)
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
    print(f"train rows: {len(train)} (scam {counts[1]}, genuine {counts[0]}); class weights {weights.tolist()}")

    collate = make_collate(tok, a.max_length)
    tl = DataLoader(TextDS(train), batch_size=a.batch_size, shuffle=True, collate_fn=collate)
    vl = DataLoader(TextDS(val), batch_size=32, collate_fn=collate)
    steps = int(len(tl) * a.epochs)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
    sched = get_linear_schedule_with_warmup(opt, int(0.06 * steps), steps)

    step, t0 = 0, time.time()
    model.train()
    while step < steps:
        for batch in tl:
            y = batch.pop("labels").to(device)
            logits = model(**{k: v.to(device) for k, v in batch.items()}).logits
            loss = loss_fn(logits, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(), sched.step(), opt.zero_grad()
            step += 1
            if step % 20 == 0 or step == steps:
                rate = (time.time() - t0) / step
                print(f"step {step}/{steps} loss {loss.item():.4f} ~{rate * (steps - step) / 60:.1f} min left", flush=True)
            if step >= steps:
                break

    from sklearn.metrics import average_precision_score, f1_score
    p, y = evaluate(model, vl, device)
    report = {"val_average_precision": float(average_precision_score(y, p)),
              "val_f1_at_0.5": float(f1_score(y, p >= 0.5)), "train_rows": int(len(train)),
              "base_model": a.model, "max_length": a.max_length, "epochs": a.epochs, "smoke": a.smoke}
    print(json.dumps(report, indent=2))
    if a.smoke:
        print("smoke test finished; model not saved")
        return
    os.makedirs(a.out, exist_ok=True)
    model.save_pretrained(a.out)
    tok.save_pretrained(a.out)
    with open(os.path.join(a.out, "veritas_meta.json"), "w") as f:
        json.dump(report, f, indent=2)
    print("saved to", a.out)


if __name__ == "__main__":
    main()
