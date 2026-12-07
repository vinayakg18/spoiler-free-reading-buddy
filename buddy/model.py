"""Shared vocabulary for the story graph."""

ENTITY_KINDS = ["Character", "Place", "Object"]

# Relationship types the extractor may use. Kept small so the graph stays tidy
# and questions map onto it cleanly.
REL_TYPES = {
    "CHILD_OF": "A is the child of B",
    "SIBLING_OF": "A is the brother or sister of B",
    "MARRIED_TO": "A is married to B",
    "RELATIVE_OF": "A is another blood relative of B (nephew, niece, uncle, aunt, cousin, grandchild); say which in the summary",
    "ENGAGED_TO": "A is engaged or romantically promised to B",
    "LOVES": "A is in love with B",
    "FRIEND_OF": "A is a friend or ally of B",
    "ENEMY_OF": "A is an enemy or rival of B",
    "WORKS_FOR": "A is employed by or serves B",
    "LIVES_AT": "A lives at place B",
    "HIDING_AT": "A is hiding at place B",
    "OWNS": "A owns or controls B",
    "WROTE": "A wrote B (a letter, note, document)",
    "SUSPECTS": "A suspects B of something",
    "KILLED": "A killed B",
    "SAME_PERSON_AS": "A is secretly the same person as B",
}
FAMILY = ["CHILD_OF", "SIBLING_OF", "MARRIED_TO", "RELATIVE_OF"]
