"""
llm.py
Bridge to the language model (Ollama): turns a question into a SQL query.
"""

import re

import ollama

MODEL_NAME = "qwen2.5-coder:3b"


def build_prompt(question: str, schema_text: str) -> str:
    """Assemble the prompt: rules + table description + examples + question."""
    return f"""You are an expert in DuckDB SQL. Translate the user's question into ONE SQL query.

Rules:
- Return ONLY the SQL query. No explanation, no markdown.
- Write a single SELECT statement. Never modify data.
- Select only the columns needed to answer the question (a name or label column plus the relevant values). Avoid SELECT *.
- Use ONLY the table and the exact column names listed below.
- Column and table names must be written exactly as shown.
- For text matching, use ILIKE (case-insensitive).
- Add LIMIT 100 unless the question asks for an aggregate or a specific number of rows.
- The question may be in any language (English, French, Arabic...).

{schema_text}

Examples (with a generic table called "t"):
Question: What are the 5 largest values of "amount"?
SQL: SELECT "name", "amount" FROM "t" ORDER BY "amount" DESC LIMIT 5

Question: Average "price" per "category"?
SQL: SELECT "category", AVG("price") AS avg_price FROM "t" GROUP BY "category" ORDER BY avg_price DESC

Question: How many rows are there?
SQL: SELECT COUNT(*) AS total_rows FROM "t"

Question: {question}
SQL:"""


def clean_sql(text: str) -> str:
    """Remove markdown fences and extra text around the SQL."""
    text = text.strip()

    fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()

    # Drop any text before the first SELECT / WITH
    start = re.search(r"\b(select|with)\b", text, re.IGNORECASE)
    if start:
        text = text[start.start():]

    return text.strip().rstrip(";").strip()


def generate_sql(question: str, schema_text: str) -> str:
    """Ask the model for a SQL query answering the question."""
    prompt = build_prompt(question, schema_text)
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0},
    )
    return clean_sql(response["message"]["content"])