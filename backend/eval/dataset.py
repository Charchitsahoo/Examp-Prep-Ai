"""A small hand-written dataset with known answers.

It is synthetic: clean, short documents written for this evaluation. Good scores here do
not show how the system does on real university papers.
"""

SYLLABUS = [
    "SYLLABUS   Course Code: CS201   Course Title: Data Structures and Algorithms",
    "Unit 1: Linear Structures",
    "Stacks, queues, linked lists",
    "Unit 2: Trees",
    "Binary search trees, AVL trees, heaps",
    "Unit 3: Graphs and Hashing",
    "Breadth first search, shortest paths, hashing",
]
TOPICS = [
    "stacks",
    "queues",
    "linked lists",
    "binary search trees",
    "avl trees",
    "heaps",
    "breadth first search",
    "shortest paths",
    "hashing",
]

# (question, marks, topic)
PAPERS = {
    2022: [
        ("Explain AVL tree rotations with an example.", 10, "avl trees"),
        ("Write a program to reverse a singly linked list.", 8, "linked lists"),
        ("Explain collision resolution in hashing.", 6, "hashing"),
        ("Differentiate between a stack and a queue.", 4, "stacks"),
        ("What is a min heap?", 2, "heaps"),
    ],
    2023: [
        ("Explain AVL tree rotations with an example.", 10, "avl trees"),
        ("Apply Dijkstra's algorithm to find the shortest path.", 10, "shortest paths"),
        ("Define a stack and list its operations.", 4, "stacks"),
        (
            "Delete a node from a binary search tree and explain the cases.",
            6,
            "binary search trees",
        ),
        ("How is a circular queue implemented using an array?", 6, "queues"),
    ],
    2024: [
        ("Construct an AVL tree for the keys 10, 20, 30, 40 and 50.", 8, "avl trees"),
        ("Explain collision resolution in hashing.", 6, "hashing"),
        (
            "Traverse a graph level by level starting from a source vertex.",
            8,
            "breadth first search",
        ),
        ("Build a max heap from the array 4, 10, 3, 5, 1.", 6, "heaps"),
        ("Insert a node at the end of a doubly linked list.", 4, "linked lists"),
    ],
}
SCANNED_YEAR = 2024  # rendered as an image, so it goes through OCR

NOTES = {
    "hashing-notes.pdf": [
        [
            "Hashing",
            "A hash function maps a key to a slot in a table of fixed size.",
            "A collision happens when two different keys map to the same slot.",
            "Separate chaining keeps a linked list of all keys that share a slot.",
            "Open addressing stores every key in the table and probes for a free slot.",
        ],
        [
            "Load factor",
            "The load factor is the number of stored keys divided by the table size.",
            "A table is usually resized and rehashed when the load factor passes 0.75.",
        ],
    ],
    "trees-notes.pdf": [
        [
            "Binary search trees",
            "Keys smaller than a node are in its left subtree and larger keys in its right.",
            "Searching takes time proportional to the height of the tree.",
        ],
        [
            "AVL trees",
            "An AVL tree keeps the heights of the two subtrees of every node within one.",
            "A right rotation fixes a left-left imbalance after an insertion.",
        ],
        [
            "Heaps",
            "In a max heap every parent is at least as large as its children.",
            "A heap is stored in an array, with the children of index i at 2i+1 and 2i+2.",
        ],
    ],
    "graphs-notes.pdf": [
        [
            "Breadth first search",
            "Breadth first search visits vertices level by level using a queue.",
        ],
        [
            "Shortest paths",
            "Dijkstra's algorithm repeatedly settles the unvisited vertex nearest the source.",
            "It gives wrong results when an edge has a negative weight.",
        ],
    ],
}

# (query, [(file, page)] that answer it). An empty list means nothing does.
RETRIEVAL = [
    ("How are hash clashes handled?", [("hashing-notes.pdf", 1)]),
    ("When should the table be made bigger?", [("hashing-notes.pdf", 2)]),
    ("What is the load factor?", [("hashing-notes.pdf", 2)]),
    ("Which tree keeps itself balanced?", [("trees-notes.pdf", 2)]),
    ("How is a left heavy insertion repaired?", [("trees-notes.pdf", 2)]),
    ("Where are a node's children kept in an array?", [("trees-notes.pdf", 3)]),
    ("How long does a lookup in a search tree take?", [("trees-notes.pdf", 1)]),
    ("In what order does BFS visit nodes?", [("graphs-notes.pdf", 1)]),
    ("Does Dijkstra work with negative edges?", [("graphs-notes.pdf", 2)]),
    ("What data structure does level order traversal use?", [("graphs-notes.pdf", 1)]),
    ("What causes a deadlock in an operating system?", []),
    ("How does TCP control congestion?", []),
    ("Explain normalisation in relational databases.", []),
    ("Who won the 1998 football world cup?", []),
    ("How does quicksort choose a pivot?", []),
    ("Describe how a B+ tree splits a leaf.", []),
]

# (question, groups of acceptable words, file that should be cited). None: not answerable.
ANSWERS = [
    ("How are collisions handled?", [["chaining"], ["open addressing"]], "hashing-notes.pdf"),
    ("When is a hash table resized?", [["0.75"]], "hashing-notes.pdf"),
    ("What balance condition does an AVL tree keep?", [["one", "1"]], "trees-notes.pdf"),
    ("How is a heap stored?", [["array"]], "trees-notes.pdf"),
    ("Why can Dijkstra fail on some graphs?", [["negative"]], "graphs-notes.pdf"),
    ("Which data structure does breadth first search use?", [["queue"]], "graphs-notes.pdf"),
    ("How does TCP control congestion?", None, None),
    ("How does quicksort choose a pivot?", None, None),
]
