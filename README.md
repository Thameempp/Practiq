# Practiq

RAG-powered PDF learning and practice platform.

Upload any document to stream answers, inspect extracted topic structures, and practice with auto-generated multiple-choice questions.

---

### Highlights

- **PDF workspace**: Upload, organize, view, and delete documents in knowledge bases.
- **Grounded chat**: Stream answers across PDFs with conversation history and source citations.
- **Document maps**: Browse extracted headings, sections, and topics; scope questions to a topic.
- **Summaries**: Summarize full PDFs or sections, with optional combined summaries across documents.
- **Practice**: Generate topic-scoped MCQs with explanations, evidence checks, and repeat-question controls.
- **Answer verification**: Check claims against PDF evidence with verdicts and cited corrections.
- **Hybrid search**: Combine vector search, BM25, topic filters, and cross-encoder reranking.
- **Workflow orchestration**: Coordinate specialist agents with streamed activity, deadlines, and cancellation.

---

### Stack

- **Backend**: Python, FastAPI, Starlette, Uvicorn, AnyIO, Pydantic, python-multipart, python-dotenv.
- **PDF processing**: PyMuPDF for text extraction, page analysis, and document structure.
- **LLM generation**: Groq SDK with `openai/gpt-oss-120b` as the default model.
- **Embeddings**: Google GenAI SDK with `gemini-embedding-2`.
- **Retrieval and ranking**: Pinecone serverless vector search, BM25 (`rank-bm25`), Sentence Transformers cross-encoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2` by default), and Hugging Face Transformers for tokenization.
- **Storage**: SQLite for document, topic, citation, and conversation records; local files for uploaded PDFs and chunk data.
- **Orchestration and streaming**: Custom Python workflow coordinator and specialist agents, bounded `ThreadPoolExecutor` workers, and HTTP text / Server-Sent Events (SSE) streaming.
- **Frontend**: React 19, React DOM, JavaScript (JSX), CSS, and Vite 8 with the React plugin.
- **PDF viewer**: PDF.js (`pdfjs-dist`).
- **Markdown and mathematics**: React Markdown, remark-gfm, remark-math, rehype-katex, and KaTeX.
- **Scrolling**: Lenis.
- **Development and testing**: Oxlint, Node.js built-in test runner, Python `unittest`, and HTTPX for API testing.

[Project workflow](backend/WORKFLOW.md)
