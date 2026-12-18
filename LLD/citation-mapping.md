# Citation mapping and answer validation (`app/answering.py`)

* The top chunks are numbered `P1..Pn` and sent inside `<passage id document page>` tags with a system instruction that they are untrusted data.
* Gemini must return JSON (enforced response schema): `answer_status`, `answer`, `claims[{text, citations[{passage, quote}]}]`, `conflicts[{description, passages}]`.
* A citation is kept only if the passage id exists and the quote (whitespace- and case-normalised, ≥ 3 characters) is a substring of that stored chunk.
* A claim is kept only if it has at least one valid citation **and** every number in the claim appears in its cited chunks.
* The summary `answer` is replaced by the verified claim texts if it contains a number not present in the cited evidence or if any claim was removed.
* Nothing verifiable → `evidence_only` with the ranked passages (or `not_found` when the model says so). Model failure → `evidence_only`.
* Each citation carries `document_id`, `filename`, `page_number`, `chunk_id`, `quote`; the UI opens the page image and highlights the quote in the transcription.
