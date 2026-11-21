# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.rag.search import get_default_retriever

retriever = get_default_retriever()
index = retriever._index

index_data = {
    "total_documents": len(retriever._doc_meta),
    "total_fragments": len(retriever._fragments),
    "vocabulary_size": len(index._df),
    "avgdl": index._avgdl,
    "top_50_frequent_terms": dict(sorted(index._df.items(), key=lambda x: x[1], reverse=True)[:50]),
    "fragments_catalog": [
        {
            "fragment_id": idx,
            "doc_id": f.doc_id,
            "title": f.title,
            "section": f.section,
            "token_length": index._doc_lengths[idx]
        }
        for idx, f in enumerate(retriever._fragments)
    ],
    "inverted_index": {
        term: {retriever._fragments[int(doc_idx)].doc_id: tf for doc_idx, tf in postings.items()}
        for term, postings in index._inverted.items()
    }
}

out_path = ROOT / "data" / "index.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(index_data, f, ensure_ascii=False, indent=2)

print(f"Index successfully exported to: {out_path}")
print(f"Stats: 30 documents, {len(retriever._fragments)} fragments, {len(index._df)} unique terms.")
