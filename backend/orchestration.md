# How orchestration works

This project implements centralized orchestration of specialized agents. It is a
workflow-based multi-agent system: application code selects a supported workflow
and coordinates specialist components. Agents do not independently negotiate,
delegate to each other, or invent execution plans.

## Request lifecycle

1. `/ask` calls the process-wide orchestrator obtained through
   `app/orchestration/service.py`.
2. `Orchestrator.prepare()` resolves intent and document/section scope, attaches
   conversation history, and calls the planner.
3. `router.py` builds an explicit `ExecutionPlan` of `TaskSpec` objects. Requests
   needing clarification or unavailable documents return a message without a plan.
4. The plan is validated, and a request-local `WorkflowState` records task status,
   evidence, results, errors, and timing.
5. `TaskExecutor` schedules ready tasks when dependencies succeed and capacity is
   available. The default shared pool has four workers and eight admission slots;
   each plan also limits its own concurrency.
6. Workflow adapters call retrieval, generation, summary, verification, or document
   structure services. Specialist agents share `BaseAgent.run()`, which checks
   cancellation before and after work and emits agent activity metadata.
7. Events reach the API as text or SSE. After execution, the coordinator invokes
   conversation persistence. Closing the stream triggers executor cleanup.

`/mcq` uses the same coordinator and executor through `Orchestrator.quiz()`, then
returns a structured response instead of streaming answer text.

```mermaid
flowchart TD
    Request[API request] --> Resolve[Resolve intent and document scope]
    Resolve --> History[Attach conversation history]
    History --> Decision{Executable decision?}
    Decision -->|No| Message[Return clarification or status]
    Decision -->|Yes| Plan[Build and validate explicit task plan]
    Plan --> Executor[Shared bounded task executor]
    Executor --> State[Request-local workflow state]
    Executor --> Workflow{Workflow adapter}
    Workflow --> QA[Retrieval and answer generation]
    Workflow --> Summary[PDF summary tasks]
    Summary --> Combined[Optional dependent consolidation]
    Workflow --> MCQ[MCQ generation and evaluation]
    Workflow --> Verify[Answer verification]
    Workflow --> Structure[Document map query]
    QA --> Events[Results, citations and activity events]
    Combined --> Events
    Summary --> Events
    MCQ --> Events
    Verify --> Events
    Structure --> Events
    Events --> Response[Streaming response or structured quiz]
```

## Specialist responsibilities

| Component | Responsibility |
| --- | --- |
| RetrievalAgent | Retrieve document-scoped evidence and context |
| PDFSummaryAgent | Summarize supplied chunks with coverage information |
| MCQGenerationAgent | Generate questions from bounded evidence |
| EvaluationAgent | Validate quiz structure, quotes, and model review results |
| AnswerVerifierAgent | Judge claims against evidence and report grounded verdicts |
| DocumentUnderstandingAgent | Build page, section, and topic structure during ingestion |

Agent calls can be nested inside one executor task. An agent is not automatically
a separate scheduled task or a separate model call. Document understanding runs
during upload before vector ingestion, outside the `/ask` task plan.

## Execution and failure behavior

- Most request plans contain one task, with multiple service or agent calls inside.
- Multi-PDF summaries run sequentially (`max_concurrency=1`) to respect provider
  pacing. Optional consolidation depends on all individual summaries succeeding.
- The executor supports dependency scheduling and concurrent independent tasks,
  even though built-in workflows make limited use of per-request parallelism.
- Task and workflow deadlines, bounded queues, cancellation checks, and shutdown
  handling constrain execution. Retries default to zero at the task level because
  provider adapters already handle retries.
- Cancellation is cooperative. A blocking provider call may continue after timeout;
  its late result is discarded and it retains its worker slot until it exits.
- Failed dependencies prevent dependent work. Streaming errors do not replay text
  already delivered to the client.

## Assessment

The design is appropriate for a PDF assistant with known workflows. Explicit
plans, document readiness checks, request-local state, shared worker limits,
dependency validation, and separation of routing from specialist services provide
a sound orchestration foundation. Mandatory quiz evaluation and selective answer
verification serve different purposes and are correctly separate workflows.

The precise description is **centralized, workflow-based multi-agent
orchestration**. It does not demonstrate autonomous collaboration or distributed
agent execution. The in-process thread pool also does not provide durable job
recovery across server restarts, and model-based reviews cannot guarantee factual
correctness.

During the project check, 381 automated tests ran: 379 passed and two errored
because sample PDFs referenced by hierarchy tests were missing from `uploads/`.
The API health endpoint returned HTTP 200. These checks support local behavior;
live provider integration and production reliability were not verified.

## Code entry points

- `app/orchestration/orchestration.py`: coordinator and request lifecycle
- `app/orchestration/routing.py`: intent and scope resolution
- `app/orchestration/router.py`: supported workflow plans
- `app/orchestration/executor.py`: scheduling and execution lifecycle
- `app/orchestration/state.py`: request and task state
- `app/orchestration/runtime.py`: cancellation and deadlines
- `app/agents/base.py`: common agent contract
- `app/api/workflow_stream.py`: API stream integration
