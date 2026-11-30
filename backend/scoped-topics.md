# How scoped topics work

A selected topic restricts evidence to a section of one PDF. The backend resolves
the selection against its stored outline and topic boundaries, rather than trusting
the title or page number supplied by the client. Mentioning a topic in a question
can influence retrieval, but an explicit selection provides the strict boundary.

## Building topic boundaries

During ingestion, document understanding reconciles the hierarchy and persists
page, section, and topic records. `services/topics/builder.py` builds a topic index
from the hierarchy and extracted page text:

1. Each outline node receives its ID, parent ID, and full title path.
2. Heading matching locates its start as a physical page and word offset.
3. Its end is the start of the next node at the same or a shallower depth. The last
   section extends to the end of the document.
4. A node is reliable only when its start and next boundary are anchored and its
   range is positive. Headings marked uncertain are not anchored.
5. Chunk indices are mapped to page and word ranges using the chunker's word spans.

A parent section therefore includes its child topics. A child stops before the
next sibling or ancestor-level section. Word offsets distinguish topics that
start on the same page.

`services/topics/storage.py` saves this index in SQLite's `document_topics` table.
Loading checks the index version, hierarchy signature, and PDF revision. When the
original PDF is available, stale indexes are rebuilt. Extracted page words are
cached by document ID and revision.

## Selecting a topic

A scope can be supplied with an `/ask` request, for example:

```json
{
  "question": "Explain this topic with examples",
  "document_id": "<document-id>",
  "scope": {
    "id": "<outline-node-id>",
    "title": "<outline-node-title>",
    "documentId": "<document-id>"
  }
}
```

Use the actual ID and title returned by the document outline. `parse_scope()`
normalizes the selection. `resolve_topics()` checks document identity, then finds
the stored node by ID, or by normalized title when an ID is absent. The match must
be unique and reliable. A mismatched document, ambiguous node, uncertain boundary,
or unavailable index rejects explicit topic resolution instead of silently treating
it as a valid selection.

`canonical_scope()` produces authoritative selection metadata from the stored
node: ID, title, document ID, starting page, and topic path.

## Applying the scope to evidence

`retrieve_evidence()` resolves topic context before calling the retrieval agent.
It also consults the revision-checked document understanding map to match relevant
topics and chapter references.

- Search text incorporates the selected topic path. Without a selection, matching
  topic titles can provide preferred topics, capped at five.
- Dense search combines document isolation with a chunk-index range restriction
  derived from the selected topic's overlapping chunks.
- `TopicContext.apply()` checks document identity and chunk locations, removes
  non-overlapping evidence, and clips overlapping text to the topic's word range.
  This handles chunks that cross a topic boundary on the same page.
- Returned chunks carry topic paths, overlapping topic IDs, and starting word
  offsets so downstream context remains source-addressable.
- Ranking and token budgets still decide how much permitted evidence reaches
  generation. Selecting a topic does not mean every word in it enters the prompt.

The vector range narrows candidates; the word-range check supplies the more precise
boundary. Topic selection is therefore more than a prompt instruction.

```mermaid
flowchart TD
    PDF[PDF pages and reconciled outline] --> Build[Anchor headings and calculate topic boundaries]
    Build --> Store[(SQLite topic index and document map)]
    Selection[Selected outline node and question] --> Resolve[Resolve document and canonical topic]
    Store --> Resolve
    Resolve --> Valid{Unique reliable topic?}
    Valid -->|No| Error[Return selection error]
    Valid -->|Yes| Search[Retrieve candidates within document and topic]
    Search --> Clip[Filter and clip evidence to page and word boundaries]
    Clip --> Rank[Rerank and apply context budget]
    Rank --> Generate[Answer, quiz or verification using scoped evidence]
    Generate --> Sources[Validate sources against selected scope where required]
```

## Behavior across workflows

QA uses the selected scope during retrieval. MCQ generation receives the selected
scope, and source checks can verify that a quoted passage lies inside it.
`source_in_scope()` checks document identity and `allows_quote()` checks normalized
quote containment within the selected page's permitted words. Answer verification
reuses retrieval's topic selection rather than maintaining separate boundaries.

Summary routing has a separate section-range path: a chapter reference or selected
node is resolved through `section_range()`. Do not assume summary selection uses
the same word-clipping path as QA retrieval.

Routing can clear a previous UI selection when the resolved request targets another
document, multiple documents, or an explicit document reference. Whole-document
summary wording can also clear the selected topic. The routed scope determines
what reaches retrieval; the UI selection alone does not override request intent.

## Limits and useful checks

Boundary accuracy depends on PDF text extraction and reliable heading anchors.
Scanned pages, missing original files, or uncertain outlines may prevent reliable
topic selection. A title mentioned in ordinary question text is a retrieval hint,
not an automatic strict scope. Quote containment establishes location, not whether
the quote logically supports every generated claim.

Relevant tests include `test_topic_index.py`, `test_topic_retrieval.py`,
`test_topic_punctuation.py`, `test_scoped_quiz_punctuation.py`,
`test_verification_topic_scope.py`, and `test_context_scoping.py` in `tests/`.
