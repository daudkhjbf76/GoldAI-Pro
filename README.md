# GoldAI

GoldAI is an AI-enabled trading assistant focused on XAUUSD (Gold).
This repository contains the backend foundation for a production-grade application.

## Phase 1 - Module 1

This module initializes the project structure, configuration, logging, database support, and a simple health API.

## Getting Started

1. Create a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   python -m pip install -U pip
   python -m pip install -r requirements.txt
   ```
3. Copy environment template:
   ```powershell
   copy .env.example .env
   ```
4. Start the app:
   ```powershell
   uvicorn backend.app:app --reload
   ```

## Project Structure

- `backend/` - backend application package
- `config/` - runtime configuration and settings
- `database/` - database engine and session management
- `models/` - SQLAlchemy ORM base definitions
- `routes/` - API route definitions
- `utils/` - logging and shared helpers
- `tests/` - unit tests
