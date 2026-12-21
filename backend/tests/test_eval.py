from eval import dataset
from eval.metrics import match, retrieval_scores, same_text


def test_text_matching_tolerates_small_differences_only():
    assert same_text("Explain AVL tree rotations.", "1. explain AVL tree rotations (10)")
    assert not same_text("Explain AVL tree rotations.", "Explain hashing.")
    assert match(["a b", "a b"], ["a b"]) == {0: 0}  # one found item counts once


def test_retrieval_scores():
    scores = retrieval_scores([({"x"}, ["y", "x"]), ({"z"}, []), (set(), []), (set(), ["y"])])
    assert scores["recall"] == 0.5
    assert scores["context precision"] == 0.25
    assert scores["mean reciprocal rank"] == 0.25
    assert scores["unanswerable queries returning nothing"] == 0.5


def test_dataset_is_consistent():
    pages = {(name, i + 1) for name, text in dataset.NOTES.items() for i in range(len(text))}
    assert all(key in pages for _, relevant in dataset.RETRIEVAL for key in relevant)
    assert all(q[2] in dataset.TOPICS for paper in dataset.PAPERS.values() for q in paper)
    assert all(source is None or source in dataset.NOTES for _, _, source in dataset.ANSWERS)
