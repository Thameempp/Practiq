# PDF backend workflow

The FastAPI application starts from `main.py`. Uploads build a document registry,
structural map, local chunk store, and Pinecone vectors. Requests resolve document
scope before executing an explicit workflow.

```mermaid
flowchart TD
    Client[Client] --> Upload[POST /upload/upload-pdf/]
    Upload --> Register[Save PDF and register document as processing]
    Register --> Extract[Extract physical pages and chunk text]
    Extract --> Map[Extract hierarchy and analyze document structure]
    Map --> SQLite[(SQLite document and structure records)]
    Map --> Embed[Google embeddings]
    Embed --> Index[(Pinecone vectors and local chunk store)]
    Index --> Ready[Mark document ready]
    Register -. Processing failure .-> Failed[Mark document failed and return error]

    Client --> Ask[POST /ask]
    Ask --> Scope[Analyze intent, conversation, document and section scope]
    Scope --> Valid{Ready documents and supported request?}
    Valid -->|No| Message[Clarification, processing, missing document or unsupported response]
    Valid -->|Yes| Plan[Build task plan and execute with deadlines and cancellation]
    Plan --> Route{Workflow}
    Route -->|Document or cross-document QA| Retrieve[Topic-aware dense and sparse retrieval]
    Index --> Retrieve
    Retrieve --> Context[Rerank and build bounded evidence context]
    Context --> Answer[Generate grounded answer with conversation context]
    Route -->|Summary| Summary[Sequential per-PDF chunk map and reduce]
    Summary --> Consolidate[Optional combined summary after all PDFs succeed]
    Route -->|Structure| Structure[Answer from persisted document map]
    SQLite --> Structure
    Route -->|Verification| Verify[Reuse evidence and optionally run bounded targeted search]
    Verify --> Verdict[Validate claims, sources and verdict consistency]
    Route -->|MCQ| Quiz[Retrieve evidence and generate quiz JSON]
    Client --> MCQ[POST /mcq]
    MCQ --> Quiz
    Quiz --> Review[Validate schema and quotes, then model quality review]
    Review --> QuizResult[Return validated quiz or error]
    Client --> VerifyAPI[POST /verify]
    VerifyAPI --> Verify
    Answer --> Output[Stream text or SSE with citations and activity events]
    Consolidate --> Output
    Summary --> Output
    Structure --> Output
    Verdict --> Output
```

Provider-backed execution requires configured Groq, Google, and Pinecone access.
Local automated tests use fixtures and injected providers; they do not establish
that live credentials, network access, or hosted models are operational.
