# RAG Module (Scientific Literature Engine)

This module implements a Retrieval-Augmented Generation (RAG) system specialized for scientific literature, with a focus on materials science and CVD synthesis.

The goal is NOT just to answer questions, but to:
- Retrieve evidence from multiple research papers
- Ground answers in specific PDF locations (page, section, figure, etc.)
- Support structured scientific knowledge (e.g., synthesis recipes)

---

## 🧠 System Overview

The RAG system is organized into 5 logical layers:

Corpus → Preprocess → Index → Retrieve → Answer


Each layer has a clear responsibility.

---

## 📁 Directory Structure

rag/
├── corpus/        # Document management
├── preprocess/    # PDF parsing & chunking
├── index/         # Embedding & FAISS index
├── retrieve/      # Retrieval logic
├── answer/        # (future) answer formatting
├── config.py      # Global paths & settings

---

## 1️⃣ Corpus Layer

📁 `rag/corpus/`

Handles document registration and metadata.

### Files
- `document_registry.py`
- `document_utils.py`
- `register_documents.py`

### Responsibilities
- Assign `doc_id`
- Store metadata (title, source, year, etc.)
- Manage document collections
- Map raw PDFs → processed documents

### Output
- `data/processed/documents.json`

---

## 2️⃣ Preprocess Layer

📁 `rag/preprocess/`

Converts raw PDFs into structured, searchable units.

### Files
- `chunker.py`
- `normalization.py`
- `recipe_utils.py`

### Responsibilities
- Extract text from PDF
- Clean noise (footer, references)
- Detect:
  - sections
  - figure captions
- Split into chunks
- Tag content:
  - materials
  - parameters
  - results
- Normalize scientific terminology
- Build structured records (recipes)

### Output
- Chunk objects
- Structured recipe records

---

## 3️⃣ Index Layer

📁 `rag/index/`

Builds vector index for fast retrieval.

### Files
- `ingest.py`

### Responsibilities
- Load all documents
- Generate chunks
- Compute embeddings
- Build FAISS index

### Output
- `data/processed/chunks.json`
- `data/index/faiss.index`

---

## 4️⃣ Retrieve Layer

📁 `rag/retrieve/`

Finds relevant evidence for a user query.

### Files
- `retriever.py`
- `recipe_loader.py`

### Responsibilities

#### Text Retrieval
- Dense vector search (FAISS)
- Query-aware reranking
- Filtering by:
  - collection
  - tags
  - intent

#### Structured Retrieval
- Search structured recipes
- Match:
  - material
  - outcome
  - mechanism

#### Query Intent Detection
- Mechanism ("why")
- Figure reference
- Growth outcome

---

## 5️⃣ Answer Layer

📁 `backend/services/`

(Not fully inside rag/, but tightly coupled)

### Files
- `rag_service.py`

### Responsibilities
- Build RAG context
- Combine:
  - text evidence
  - structured recipes
- Construct prompt
- Generate final answer

---

## 🔑 Core Data Models

### 1. Document

Represents a paper.

```json
{
  "doc_id": "...",
  "title": "...",
  "source": "...",
  "year": 2026,
  "collection": "cvd_2d_core"
}

2. Chunk (Evidence Unit)

Smallest retrieval unit.
{
  "chunk_id": "...",
  "doc_id": "...",
  "page": 4,
  "section": "...",
  "source_type": "paragraph | figure_caption",
  "figure_id": "Figure 2",
  "text": "...",
  "material_tags": [],
  "parameter_tags": [],
  "result_tags": []
}

3. Structured Recipe

Extracted synthesis knowledge.

{
  "recipe_id": "...",
  "doc_id": "...",
  "material": "graphene",
  "growth_outcome": "monolayer",
  "precursors": ["methane"],
  "substrate": "copper",
  "mechanism": "...",
  "page": 4
}

🔄 End-to-End Flow
User Question
    ↓
Query Intent Detection
    ↓
Recipe Retrieval (structured)
    ↓
Chunk Retrieval (FAISS)
    ↓
Reranking
    ↓
Context Assembly
    ↓
LLM Answer

🎯 Design Goals

This RAG system is designed to:
	•	Support multi-document reasoning
	•	Provide traceable answers
	•	Enable PDF-level grounding
	•	Scale to thousands of papers
	•	Combine:
	•	unstructured text
	•	structured scientific knowledge

⸻

🚧 Future Extensions

Planned improvements:

Retrieval
	•	Hybrid search (BM25 + dense)
	•	Cross-encoder reranking

Preprocessing
	•	Table extraction
	•	Equation extraction
	•	Better section hierarchy

Structured Data
	•	Results database
	•	Figure database
	•	Table database

UI Integration
	•	Clickable PDF links (#page=...)
	•	Evidence cards
	•	Figure previews

⸻

⚠️ Important Notes
	•	Retrieval is evidence-driven: answers must come from chunks
	•	Structured recipes are preferred when available
	•	Avoid hallucination: system must say “not enough information” if needed

⸻

✅ Current Status

✔ Multi-document retrieval
✔ Page-level citation
✔ Figure-aware retrieval (basic)
⚠ Structured recipe integration (needs improvement)
🚧 Table / equation support (planned)

⸻

👨‍🔬 Philosophy

This is not just a chatbot.

This is a scientific evidence engine:
	•	Documents → Evidence → Knowledge → Answers