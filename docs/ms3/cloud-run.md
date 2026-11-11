# November 5 cloud search verification

The deployment served the MS2 MiniLM and Chroma retrieval baseline. The saved health response identifies 36 courses, 46 chunks and dataset version `sha256-09fc6649582f`.

1. [Build and revisions](evidence/deployment.json) records the successful Cloud Build ID and the same image digest on revisions 00001 and 00002. [Source checksums](evidence/source-sha256.txt) identify the exact build inputs.
2. [First live request and response](evidence/smoke.json) records the query “machine learning and statistical inference” with `top_k=3`. The API returned COMPSCI 1810, STAT 111 and COMPSCI 2823R in order.
3. [Fresh revision request and response](evidence/restart-smoke.json) shows the same dataset, ranking and scores after redeployment. Blank input returned 422.
4. [Cloud Logging excerpt](evidence/search-log.json) records the fresh revision serving that dataset, the successful POST, and the same three course IDs. The request came from the smoke-test client. This run exercised the private backend API.

The two smoke-test records and source checksums are original exports. The deployment and log JSON files contain selected fields from the original Google Cloud exports. These records cover retrieval deployment and restart verification. Training and reranking require their own run evidence.
