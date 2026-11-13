"""Indexing job entrypoint; reuse the API's course schema and retrieval code.

This job does not prepare relevance labels or train a ranker.
"""
from wayfind_retrieval.index import main

if __name__ == "__main__":
    main()
