# Practiq Project Summary

Practiq is a study workspace for PDFs. Students can upload a textbook, browse its chapters, ask questions, open the cited pages, generate summaries, and practice with multiple-choice questions based on the book.

## What I built

> I built Practiq so students can ask questions about their textbooks and go straight to the page that supports the answer. When a PDF is uploaded, I extract the text and make it searchable. A question pulls up the most relevant passages and gives them to the AI to write the answer. The same document also powers chapter summaries and practice questions.

That question-answering approach is called **retrieval-augmented generation (RAG)**. Retrieval is the search step. Generation is the step that turns the passages into an answer.

## Tools and what they do

| Tool | How Practiq uses it |
| --- | --- |
| React and Vite | Run the web app for uploads, the book outline, chat, and practice. |
| FastAPI and Pydantic | Receive PDF uploads and API requests, validate request data, and stream responses. |
| PyMuPDF | Extract selectable text by page and inspect headings, images, page labels, and possible table regions. |
| Gemini embeddings (`gemini-embedding-2`) | Turn each text chunk and the student's question into a list of numbers that can be compared by meaning. |
| Pinecone | Store the chunk vectors with document and page information, then find vectors similar to the question. |
| BM25 (`rank-bm25`) | Rank chunks by the question's words. This helps with specific terms such as a function name or a formula label. |
| Sentence Transformers cross-encoder | Score each shortlisted passage together with the original question to put stronger matches first. |
| Groq (`openai/gpt-oss-120b` by default) | Generate chat answers, summaries, and quizzes and review answers against evidence. |
| LangGraph and Python workflow code | LangGraph branches between casual chat and a document request. The Python coordinator resolves the workflow and runs its tasks with deadlines and cancellation. |
| SQLite and local files | SQLite stores the document registry, outlines and maps, citation records, chat state, and practice history. Local files hold the original PDFs and a copy of the chunks. |
| PDF.js | Open the original PDF at the cited page and highlight the passage when it can be matched to the viewer's text. |

## How the main features work

### 1. Upload a PDF and build the searchable index

1. The frontend sends the file to `POST /upload/upload-pdf/`. FastAPI gives it a unique document ID, records it as `processing`, and saves the original PDF locally.
2. PyMuPDF reads the selectable text page by page. The pipeline cleans common page noise and splits each page into chunks of **up to 120 words with 30 words of overlap**. Each chunk keeps its physical PDF page number.
3. The document map records the outline, probable sections, and extraction issues. If headings can be tied to the original text, the resulting topic index lets a user search within a selected chapter or section.
4. The pipeline sends chunk text to Gemini for embeddings. It saves the resulting vectors, text, and page metadata in Pinecone and keeps a local copy of the chunks for keyword search.
5. The backend marks the document `ready` after processing and indexing succeed. If processing raises an error, the record becomes `failed` and the upload response asks the user to retry.

**Why 120 words?** A small chunk keeps a search result focused on one idea. The overlap carries some context across chunk boundaries, and keeping chunks within a page makes page citations straightforward. This is the current default. The project does not report a benchmark that establishes it as the best size.

### 2. Ask a question and retrieve passages

1. `POST /ask` works out what the user wants and which PDFs or sections are in scope. If a request such as “Summarize” could refer to several PDFs, the app asks which one to use. For a question like “How many pages does this book have?”, it can answer straight from the stored document map. A greeting goes straight to chat without a PDF search.
2. For a PDF question, Practiq runs two searches. Pinecone finds passages with similar meaning. BM25 finds passages with matching words. Both searches respect the resolved document and topic scope.
3. The retrieval agent combines the lists by rank, can add nearby chunks for context, then scores each candidate against the question with the cross-encoder. It drops duplicate text and selects the strongest passages that fit the context budget. The default final limit for single-document retrieval is six chunks.
4. The answer model receives the question and those passages with source IDs. The backend streams the response and turns recognized IDs into clickable citations. With no passages to send, it returns “I cannot find that information in the document” before calling the answer model.

**Example.** A student asks “Why does binary search need sorted input?” BM25 helps surface the exact term “binary search.” Vector search can also surface wording like “discard half the search range.” The reranker brings the passages that explain the sorted-input requirement to the top. The answer can then link back to the textbook page.

For follow-ups like “Can you explain that again?”, the backend uses the conversation ID and recent context to resolve what “that” means. It runs a fresh PDF search for the follow-up. For questions across several books, the backend retrieves evidence per book and balances the selected passages within a shared budget.

### 3. Open a citation and verify an answer

- **Open a source.** The backend provides the citation ID and checks that it belongs to the available passages. PDF.js opens the original page. If it can match one clear instance of the quote, it highlights it. Otherwise, the viewer still opens the page and shows the quoted text.
- **Recheck a claim.** When a student says “Are you sure?” in chat or uses the quiz verification button (`POST /verify`), the verifier pulls out factual claims and starts with the original citations. The backend checks whether the cited quote actually appears on that PDF page. A model then judges whether the quote supports the claim.
- **Handle weak or wrong answers.** For an unresolved claim, the verifier can search again for evidence. If the evidence contradicts the claim, it can return a cited correction. When evidence is still missing, it reports insufficient evidence. It can also report partial support or conflicting sources.

### 4. Summarize a whole PDF or a chapter

A full-book summary reads the available text from every physical page of the original PDF. A chapter summary uses the resolved page range. On large books, the pipeline selects useful excerpts from each readable page, groups the material so it fits in model requests, and writes short notes for each group. It then merges those notes and streams the final summary. This is commonly called **map/reduce summarization**.

This flow keeps later chapters in the input and records which pages were read and which had no text. Long runs pace provider requests and save completed notes as checkpoints so successful work can be reused. If the original PDF is unavailable, the indexed fallback must contain all the expected chunks before the app treats it as a complete source.

### 5. Generate practice questions

`POST /mcq` resolves the document and topic, finds relevant passages, and asks the model for structured questions with options, an answer, an explanation, and supporting quotes. Code checks the response format and source quotes, and a model review checks that the evidence supports the answer. The frontend starts with five questions and requests one replacement after each newly answered question. Saved question history and duplicate checks stop reused questions from returning. If the topic runs out of distinct supported questions, practice pauses and keeps the questions already loaded.

### 6. Show progress while work runs

The web app uses **server-sent events (SSE)** to receive answer text, progress, citations, and completion or error events. That lets the UI show what is happening while a long summary runs. **Stop** cancels the browser request, and the backend checks for cancellation between steps. If a provider call was already running, its eventual result is discarded after cancellation.

## Common problems and how the code handles them

| Problem | What happens today |
| --- | --- |
| The answer is missing from the PDF | If retrieval returns no evidence, the answer model is skipped. If a user rechecks a claim and the verifier finds too little evidence, the claim is marked as having insufficient evidence. |
| Search brings back the wrong chapter | An explicit chapter or topic is checked against the stored boundaries. Search and nearby-chunk expansion stay within those boundaries. An ambiguous selection asks for clarification. |
| Several passages repeat the same text | Final selection removes exact duplicates and uses a small overlap penalty to make room for other relevant evidence. |
| A summary used to miss later chapters | Full-PDF summaries now open the original and process material from every readable page. The fallback checks that all indexed chunks are present. |
| A PDF is scanned | The app flags image-heavy pages with little selectable text. Scan text is unavailable until OCR is added, so the summary can report those pages as textless. |
| A table extracts in the wrong order | PyMuPDF can detect some table regions and captions, but search uses extracted text. If rows or columns are mixed, their relationships are unreliable. A table parser that preserves cell and header positions would address this. |
| A model request is throttled | The summary workflow limits request and token rates, waits for capacity, retries temporary failures within limits, and reuses completed checkpoints. |
| An upload fails or two files share a name | The UI uploads files one at a time within the browser and can continue after a file fails. The backend stores each file under its own generated ID. |
| The user picks the wrong file or changes topics | Document choices use stored IDs. The backend asks for clarification when names are ambiguous and loads chat history only when the document and section still match. |

## How I would scale to a thousand simultaneous uploads

Today, the backend saves PDFs locally and the upload request waits for indexing to finish. The browser's upload queue only manages files from that browser.

1. **Accept the file quickly.** Save it to shared object storage, record its status in a shared database, then queue a job and return `processing` right away.
2. **Run indexing in background workers.** Workers would read the PDF, split the text, create embeddings in batches, and write to Pinecone. Cap concurrency to stay within provider limits and keep uploads from slowing down chat. Add workers as queue depth grows, within that capacity.
3. **Make retries safe.** Use stable document and chunk IDs so a retried job can update the same records. Mark a book `ready` only when its index is complete and show `failed` for jobs that exhaust retries.
4. **Keep each student's books private.** Add authentication and check on the server that the student owns or can access the book, chat, and citation. The current app scopes records by knowledge-base IDs and does not have account login.
5. **Measure before calling it ready.** Load-test a mix of short notes and long textbooks. Watch queue wait time, successful indexing rate, provider throttling, and chat latency during the burst.

## How to talk about testing

- **Retrieval.** Existing automated tests check ranking, topic boundaries, and source page selection. One integration test expects a binary-search question to surface a passage from page 2. Its provider results are mocked. For real textbooks, I'd label the correct page or passage for each question and measure how often that evidence appears in the top few results.
- **Grounding.** Tests exercise missing evidence, fabricated quotes, scope mismatches, and cited corrections. To evaluate real answer quality, I'd read each generated claim alongside the cited page and score whether the passage supports it.
- **Long files and practice.** Tests cover later-page coverage, missing chunks, provider pacing, cancellation, and skipped duplicate quiz questions. The project records fixture-based checks for long PDFs. Large-upload throughput would need its own load test.

## Running it locally

The backend's documented development version is Python 3.13. From `pdf-proj/backend`, set up the virtual environment and copy the configuration template.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

Set `GROQ_API_KEY`, `GOOGLE_API_KEY`, and `PINECONE_API_KEY` in `backend/.env`, then run `python main.py`. The backend defaults to `http://127.0.0.1:8000`. Check `GET /health` if the frontend cannot connect. The first operation that needs Pinecone creates the index if it is missing.

In a second terminal, from `pdf-proj/frontend`, run `npm ci` and `npm run dev` with Node 20.19+ on the 20.x line or Node 22.12+. The frontend normally uses port `5173`. `VITE_API_URL` overrides the frontend's backend address.

For backend tests, install `requirements-dev.txt` in the virtual environment, then use `python -m unittest discover -s tests -t .` from `backend`. Run frontend tests with `npm test` from `frontend`.

## Where to find this in the code

| Area | Starting points in the Practiq repository |
| --- | --- |
| Upload and chunking | [Upload route](../pdf-proj/backend/app/routes/upload.py), [upload pipeline](../pdf-proj/backend/app/services/upload_pipeline.py), [chunker](../pdf-proj/backend/app/services/chunker.py) |
| API and routing | [FastAPI endpoints](../pdf-proj/backend/app/api/api.py), [request routing](../pdf-proj/backend/app/orchestration/routing.py), [workflow diagram](../pdf-proj/backend/WORKFLOW.md) |
| Search and answers | [Retrieval agent](../pdf-proj/backend/app/agents/retrieval_agent.py), [answer generator](../pdf-proj/backend/app/services/generator.py), [retrieval integration test](../pdf-proj/backend/tests/test_retrieval_integration.py) |
| Citations and verification | [Citation handling](../pdf-proj/backend/app/citations/markers.py), [answer verifier](../pdf-proj/backend/app/agents/answer_verifier_agent.py), [PDF evidence checks](../pdf-proj/backend/app/services/verification/evidence.py) |
| Structure and summaries | [Page inspection](../pdf-proj/backend/app/services/understanding/inventory.py), [summary agent](../pdf-proj/backend/app/agents/pdf_summary_agent.py), [large-PDF summary flow](../pdf-proj/backend/project/large-pdf-summary-pacing.md) |
| Practice and frontend | [MCQ generation agent](../pdf-proj/backend/app/agents/mcq_generation_agent.py), [practice refill queue](../pdf-proj/frontend/src/services/practiceQueue.js), [streaming hook](../pdf-proj/frontend/src/hooks/useTextStream.js), [PDF viewer](../pdf-proj/frontend/src/components/pdf/PdfViewer.jsx) |
