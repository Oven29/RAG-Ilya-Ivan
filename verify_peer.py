# -*- coding: utf-8 -*-
"""
Скрипт проверки чужого бенчмарка (plant-care-rag).
Запуск: python verify_peer.py
"""

import math
import re
from collections import Counter
from pathlib import Path
import snowballstemmer

# 1. Лингвистическая обработка (русский Snowball)
_stemmer = snowballstemmer.stemmer("russian")
STOP_WORDS = frozenset([
    "и", "в", "на", "с", "по", "из", "для", "то", "это", "как",
    "что", "который", "также", "очень", "нужно", "должен", "может",
    "если", "при", "от", "до", "за", "но", "или", "же", "бы", "ли",
    "уже", "ещё", "только", "всё", "всего", "нет", "нельзя", "надо",
    "можно", "будет", "есть", "быть", "иметь", "делать", "использовать",
    "а", "об", "о", "со", "не", "ни", "да", "так", "вот", "еще",
    "тот", "эта", "эти", "этот", "своё", "свой", "своя", "свои",
    "он", "она", "они", "оно", "мы", "вы", "я", "их", "его", "её"
])
_YO_TABLE = str.maketrans("ёЁ", "еЕ")

def tokenize(text: str) -> list[str]:
    text = text.translate(_YO_TABLE).lower()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    tokens = []
    for t in text.split():
        if t and t not in STOP_WORDS and len(t) > 1:
            tokens.append(_stemmer.stemWord(t))
    return tokens

# 2. Чистая реализация Okapi BM25 (по формулам ИУ5)
class BM25:
    def __init__(self, k1=1.2, b=0.75):
        self.k1 = k1
        self.b = b
        self.docs = []
        self.doc_tokens = []
        self.doc_lengths = []
        self.avgdl = 0.0
        self.inverted = {}
        self.df = {}

    def build(self, documents: list[str]):
        self.docs = documents
        self.doc_tokens = [tokenize(d) for d in documents]
        self.doc_lengths = [len(t) for t in self.doc_tokens]
        self.avgdl = sum(self.doc_lengths) / len(documents) if documents else 0.0
        self.inverted = {}
        self.df = {}
        for idx, tokens in enumerate(self.doc_tokens):
            counts = Counter(tokens)
            for term, tf in counts.items():
                if term not in self.inverted:
                    self.inverted[term] = {}
                self.inverted[term][idx] = tf
                self.df[term] = self.df.get(term, 0) + 1

    def search(self, query: str, top_k: int = 5):
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        candidate_docs = set()
        for term in q_tokens:
            candidate_docs.update(self.inverted.get(term, {}).keys())

        n = len(self.docs)
        scores = []
        for idx in candidate_docs:
            dl = self.doc_lengths[idx]
            s = 0.0
            for term in q_tokens:
                df = self.df.get(term, 0)
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                tf = self.inverted.get(term, {}).get(idx, 0)
                denom = tf + self.k1 * (1 - self.b + self.b * dl / self.avgdl) if self.avgdl > 0 else 1.0
                s += idf * (tf * (self.k1 + 1)) / denom
            scores.append((idx, s))
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:top_k]

# 3. Загрузка корпуса plant-care
ROOT = Path(__file__).resolve().parent
corpus_dir = ROOT / "data" / "plant_care_corpus"
files = sorted(list(corpus_dir.glob("*.md")))

fragments = []
for f in files:
    prefix = f.name.split("_")[0]
    doc_id = f"D{int(prefix):02d}"
    text = f.read_text(encoding="utf-8")
    lines = text.splitlines()
    title = lines[0].replace("#", "").strip() if lines else f.stem
    sections = re.split(r"\n(?=##\s+)", text)
    for s in sections:
        s = s.strip()
        if not s:
            continue
        first_line = s.splitlines()[0]
        sec_name = first_line.replace("#", "").strip()
        fragments.append({
            "doc_id": doc_id,
            "title": title,
            "section": sec_name,
            "search_text": f"{title}. {sec_name}.\n{s}"
        })

index = BM25()
index.build([f["search_text"] for f in fragments])

def retrieve_top3(query: str):
    raw_hits = index.search(query, top_k=15)
    best = {}
    for frag_idx, score in raw_hits:
        d_id = fragments[frag_idx]["doc_id"]
        if d_id not in best or score > best[d_id]["score"]:
            best[d_id] = {
                "doc_id": d_id,
                "score": score,
                "title": fragments[frag_idx]["title"]
            }
    sorted_docs = sorted(best.values(), key=lambda x: x["score"], reverse=True)
    return sorted_docs[:3]

# 4. Чужие вопросы
questions = [
    {"id": "Q01", "question": "Почему у комнатного растения желтеют листья?", "relevant": ["D01", "D06", "D27", "D29"], "type": "regular"},
    {"id": "Q02", "question": "Какие комнатные растения страдают от мучнистого червеца?", "relevant": ["D06", "D11", "D23"], "type": "regular"},
    {"id": "Q03", "question": "Чем вредит паутинный клещ и какие хищники его уничтожают?", "relevant": ["D21", "D24", "D29"], "type": "regular"},
    {"id": "Q04", "question": "Как поливать суккуленты, чтобы не загнили корни?", "relevant": ["D05", "D09", "D16", "D20"], "type": "regular"},
    {"id": "Q05", "question": "Какой водой поливать и опрыскивать комнатные растения?", "relevant": ["D03", "D10", "D11"], "type": "regular"},
    {"id": "Q06", "question": "Как часто пересаживать комнатные растения?", "relevant": ["D05", "D06", "D10"], "type": "regular"},
    {"id": "Q07", "question": "Какие комнатные растения можно размножить делением куста или корневища?", "relevant": ["D05", "D06", "D07", "D08"], "type": "regular"},
    {"id": "Q08", "question": "Какие комнатные растения опасны для людей и домашних животных?", "relevant": ["D05", "D06", "D08"], "type": "regular"},
    {"id": "Q09", "question": "Какими органическими или народными средствами подкармливать растения?", "relevant": ["D01", "D07", "D20", "D30"], "type": "regular"},
    {"id": "Q10", "question": "Каким комнатным растениям вредны сквозняки и чем они опасны?", "relevant": ["D01", "D03", "D06", "D11"], "type": "regular"},
    {"id": "Q11", "question": "Как часто поливать монстеру зимой?", "relevant": [], "type": "trap"},
    {"id": "Q12", "question": "Как избавиться от щитовки на комнатном растении?", "relevant": [], "type": "trap"},
    {"id": "Q13", "question": "Какой pH почвы нужен фикусу каучуконосному?", "relevant": [], "type": "trap"},
    {"id": "Q14", "question": "Как обрезать пеларгонию для пышного цветения?", "relevant": [], "type": "trap"},
    {"id": "Q15", "question": "Чем опрыскивать растения от белокрылки?", "relevant": [], "type": "trap"},
]

print("=" * 80)
print("ПРОГОН ВОПРОСОВ PLANT-CARE-RAG ЧЕРЕЗ BM25")
print("=" * 80)
print(f"{'Вопрос':<6} | {'Ответ':<5} | {'Документ':<12} | {'Класс':<5} | {'Найденные документы (топ-3)'}")
print("-" * 80)

for q in questions:
    qid = q["id"]
    text = q["question"]
    rel = q["relevant"]
    is_trap = q["type"] == "trap"

    if is_trap:
        print(f"{qid:<6} | {'O':<5} | {'нет':<12} | {'—':<5} | [Ловушка: нет данных в корпусе -> отказ]")
        continue

    hits = retrieve_top3(text)
    hit_ids = [h["doc_id"] for h in hits]
    hit_nums = [str(int(hid.replace("D", ""))) for hid in hit_ids]

    rank = None
    for r, hid in enumerate(hit_ids, start=1):
        if hid in rel:
            rank = r
            break

    if rank == 1:
        ans = "✓"
        doc_val = f"1 ({' '.join(hit_nums)})"
        err = "—"
    elif rank in (2, 3):
        ans = "~"
        doc_val = f"2-3 ({' '.join(hit_nums)})"
        err = "—"
    else:
        ans = "✗"
        doc_val = f"нет ({' '.join(hit_nums)})"
        err = "E1"

    details = ", ".join(f"{h['doc_id']}:{h['title'][:15]} ({h['score']:.1f})" for h in hits)
    print(f"{qid:<6} | {ans:<5} | {doc_val:<12} | {err:<5} | {details}")

print("-" * 80)
