# AI Chat System (RAG for Scientific Literature)

## Overview
A retrieval-augmented QA system for scientific papers, focusing on:
- CVD synthesis
- 2D materials
- Evidence-grounded answers

## Features
- Hybrid retrieval (dense + BM25 + metadata)
- Citation panel with PDF viewer
- Evidence highlighting (in progress)
- Query intent detection
- Multi-paper vs single-paper reasoning

## Demo
<img width="1728" height="999" alt="Bildschirmfoto 2026-04-30 um 15 06 03" src="https://github.com/user-attachments/assets/c5287fff-0543-4b2f-9ef2-ad1507d75269" />


## How to run

### Backend
uvicorn backend.main:app --reload

### Frontend
open http://127.0.0.1:8000

## Project Structure
backend/
frontend/
data/
scripts/

## Roadmap
- [ ] Recipe extraction
- [ ] PDF highlight
- [ ] Multi-paper synthesis improvement
