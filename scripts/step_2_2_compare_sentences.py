"""Step 2.2: do the numbers really capture meaning?

    python scripts/step_2_2_compare_sentences.py
"""

from audit_assistant.embeddings import cosine_similarity, embed

# The sentence we compare everything against.
main = "Misstatements below the clearly trivial threshold need not be accumulated."

# Change these, or add your own!
others = [
    "Very small errors in the accounts can be ignored.",         # same idea, different words
    "Performance materiality is 50% to 75% of overall materiality.",  # related audit topic
    "The threshold of the front door is clearly broken.",        # same words, different idea
    "My cat likes to sleep in the sun.",                         # nothing in common
]

# One call to Azure for all the sentences.
main_vector, *other_vectors = embed([main, *others])

# Score each sentence against the main one, then print the closest first.
scores = [(cosine_similarity(main_vector, v), text) for v, text in zip(other_vectors, others)]

print("Compared with:", main, "\n")
for score, text in sorted(scores, reverse=True):
    print(f"{score:.2f}  {text}")
