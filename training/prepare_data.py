"""Build train / validation / test splits from EMSCAD and the synthetic India offers.

* EMSCAD: text fields are joined into one document; stratified 70 / 15 / 15 split.
* Synthetic: deduplicated, then split by ``group`` (phrasing skeleton) so that about 20% of
  examples come from skeletons never seen in training. Of the remaining groups, a small share
  goes to validation.
* Exact and near-duplicate texts (same normalised text) are removed across all sources, and no
  normalised text may appear in more than one split.

Usage: python training/prepare_data.py
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import random
import re
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
TEXT_COLS = ["title", "location", "company_profile", "description", "requirements", "benefits", "salary_range"]


def clean(text: str) -> str:
    text = html.unescape(str(text))
    text = re.sub(r"#(URL|EMAIL|PHONE)_[0-9a-f]+#", lambda m: f"[{m.group(1).lower()}]", text)
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z][a-z])", " ", text)  # EMSCAD glues sentences together
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def norm_key(text: str) -> str:
    t = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return hashlib.sha1(t.encode()).hexdigest()


def load_emscad(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    parts = []
    for col in TEXT_COLS:
        label = col.replace("_", " ").title()
        parts.append(df[col].fillna("").astype(str).map(lambda v, l=label: f"{l}: {v}" if v.strip() else ""))
    text = parts[0]
    for p in parts[1:]:
        text = text.str.cat(p, sep="\n")
    out = pd.DataFrame({
        "text": text.map(lambda t: clean("\n".join(x for x in t.split("\n") if x))),
        "label": df["fraudulent"].astype(int),
        "source": "emscad", "family": "emscad", "group": "emscad", "channel": "job_post",
    })
    return out[out.text.str.len() > 40]


def load_synthetic(paths: list[Path]) -> pd.DataFrame:
    rows = []
    for p in paths:
        if p.exists():
            rows += [json.loads(line) for line in p.open(encoding="utf-8")]
    return pd.DataFrame(rows)


def group_split(df: pd.DataFrame, test_frac: float, val_frac: float, seed: int):
    """Assign whole groups to test (~test_frac of rows per label), then whole groups to val.

    Validation groups are also unseen in training, so the blend is calibrated on the same kind of
    distribution shift it will face on the test set (and in real use).
    """
    rng = random.Random(seed)
    split = pd.Series("train", index=df.index)
    for label in (0, 1):
        sub = df[df.label == label]
        groups = list(sub.group.unique())
        rng.shuffle(groups)
        sizes = sub.group.value_counts()
        for name, frac in (("test", test_frac), ("val", val_frac)):
            target, held = frac * len(sub), 0
            for g in list(groups):
                if held >= target:
                    break
                if held + sizes[g] > target * 1.6 and held > 0:
                    continue
                split[sub.index[sub.group == g]] = name
                groups.remove(g)
                held += sizes[g]
    return split


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emscad", default=str(ROOT / "data/raw/fake_job_postings.csv"))
    ap.add_argument("--synthetic", nargs="*", default=[str(ROOT / "data/synthetic/synthetic_offers.jsonl")],
                    help="synthetic JSONL files to split and train on (LLM-generated offers are kept "
                         "out by default and used as an external test set by evaluate.py)")
    ap.add_argument("--out", default=str(ROOT / "data/processed"))
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    em = load_emscad(Path(a.emscad))
    syn_paths = [Path(p) for p in a.synthetic]
    # LLM-written training offers from generators other than the held-out one (Qwen2.5-1.5B)
    syn_paths += sorted((ROOT / "data/synthetic").glob("llm_train_*.jsonl"))
    real_train = ROOT / "data/real/processed/train.jsonl"
    if real_train.exists():
        syn_paths.append(real_train)  # real offers are split by group like the synthetic ones
    syn = load_synthetic(syn_paths)
    stats = {"emscad_raw": len(em), "synthetic_raw": len(syn)}

    for name, df in (("em", em), ("syn", syn)):
        df["key"] = df.text.map(norm_key)
    # drop duplicates, and drop keys with conflicting labels
    conflicts = set(em.groupby("key").label.nunique().loc[lambda s: s > 1].index)
    em = em[~em.key.isin(conflicts)].drop_duplicates("key")
    syn = syn.drop_duplicates("key")
    syn = syn[~syn.key.isin(set(em.key))]
    stats.update(emscad_dedup=len(em), synthetic_dedup=len(syn), emscad_label_conflicts=len(conflicts))

    em_train, em_tmp = train_test_split(em, test_size=0.30, stratify=em.label, random_state=a.seed)
    em_val, em_test = train_test_split(em_tmp, test_size=0.50, stratify=em_tmp.label, random_state=a.seed)
    em_train, em_val, em_test = em_train.assign(split="train"), em_val.assign(split="val"), em_test.assign(split="test")

    syn = syn.assign(split=group_split(syn, test_frac=0.20, val_frac=0.15, seed=a.seed))

    allrows = pd.concat([em_train, em_val, em_test, syn], ignore_index=True)
    assert allrows.key.is_unique, "a normalised text appears twice"
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cols = ["text", "label", "source", "family", "group", "channel", "split"]
    for s in ("train", "val", "test"):
        allrows[allrows.split == s][cols].to_json(out / f"{s}.jsonl", orient="records", lines=True, force_ascii=False)

    summary = allrows.groupby(["split", "source", "label"]).size().unstack(fill_value=0)
    stats["held_out_synthetic_groups"] = sorted(syn[syn.split == "test"].group.unique().tolist())
    stats["synthetic_test_share"] = round(float((syn.split == "test").mean()), 3)
    (out / "stats.json").write_text(json.dumps(stats, indent=2))
    print(summary)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
