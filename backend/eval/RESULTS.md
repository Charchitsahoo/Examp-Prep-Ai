# Evaluation results

Run on 2026-12-21, Gemini model gemini-3.5-flash-lite, 78 s. Embeddings BAAI/bge-small-en-v1.5, reranker Xenova/ms-marco-MiniLM-L-6-v2.

The dataset is small and synthetic (16 retrieval queries, 15 questions, 8 chat questions), so these scores are a regression check, not a measure of quality on real papers. Faithfulness is judged by the same model family that writes the answers.

## Retrieval

| Measure | Score |
|---|---|
| recall | 100% |
| context precision | 77% |
| mean reciprocal rank | 1.00 |
| unanswerable queries returning nothing | 100% |

## Extraction

| Measure | Score |
|---|---|
| question recall | 100% |
| question precision | 100% |
| marks accuracy | 100% |
| question recall on the scanned paper (OCR) | 100% |
| syllabus topic recall | 100% |
| syllabus topic precision | 100% |

## Topic mapping

| Measure | Score |
|---|---|
| topic mapping accuracy | 93% |
| topics with the correct appearance count | 89% |

## Answers

| Measure | Score |
|---|---|
| answer relevance (expected facts present) | 100% |
| citation correctness (only the right file) | 100% |
| faithfulness (claims supported, model-judged) | 100% |
| unanswerable questions not answered | 100% |

## Details

- Mapping method: language model.
- 2022 "Differentiate between a stack and a queue.": expected stacks, got ['queues', 'stacks'].
