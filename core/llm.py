"""
llm.py
Bridge to the language model (Ollama): turns a question into a SQL query.
"""

import re

import ollama
import pandas as pd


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

Question: Are "price" and "amount" correlated?
SQL: SELECT CORR("price", "amount") AS correlation FROM "t"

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

def _fmt(value) -> str:
    """Format a number with thousands separators."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if float(value).is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}"
    return str(value)


def key_facts(result_df: pd.DataFrame) -> str:
    """Compute exact facts with pandas, so the model does not have to."""
    numeric = [
        c for c in result_df.columns
        if pd.api.types.is_numeric_dtype(result_df[c])
        and not pd.api.types.is_bool_dtype(result_df[c])
    ]
    labels = [c for c in result_df.columns if c not in numeric]

    facts = [f"Number of rows: {len(result_df)}"]
    if numeric and result_df[numeric[0]].notna().any():
        num = numeric[0]
        top = result_df.loc[result_df[num].idxmax()]
        low = result_df.loc[result_df[num].idxmin()]
        top_label = f"{top[labels[0]]} " if labels else ""
        low_label = f"{low[labels[0]]} " if labels else ""
        facts.append(f"Highest {num}: {top_label}({_fmt(top[num])})")
        facts.append(f"Lowest {num}: {low_label}({_fmt(low[num])})")
        facts.append(f"Mean {num}: {_fmt(result_df[num].mean())}")
        facts.append(f"Median {num}: {_fmt(result_df[num].median())}")
    return "\n".join(facts)


def summarize_result(question: str, result_df, max_rows: int = 30) -> str:
    """Ask the model to phrase a short summary from facts computed in Python."""
    if result_df is None or result_df.empty:
        return "The query returned no rows."

    facts = key_facts(result_df)
    preview = result_df.head(max_rows).to_string(index=False)
    prompt = f"""You are a data analyst. Write a summary of exactly 2 to 3 sentences of plain prose.
Do NOT use bullet points and do NOT list every row.
Build the summary from the KEY FACTS below, copying names and numbers exactly as written.
Use the table only for extra context. Do not invent anything.
Answer in the same language as the question.

Question: {question}

KEY FACTS (exact, computed by the program):
{facts}

Table (first {min(len(result_df), max_rows)} rows):
{preview}

Answer:"""
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0.2},
    )
    return response["message"]["content"].strip()


def fix_sql(question: str, schema_text: str, bad_sql: str, error: str) -> str:
    """Ask the model to correct a SQL query that failed, using the error message."""
    prompt = f"""You are an expert in DuckDB SQL. The query below failed. Fix it.

Rules:
- Return ONLY the corrected SQL query. No explanation, no markdown.
- Write a single SELECT statement. Never modify data.
- Use ONLY the table and the exact column names listed below.
- The corrected query MUST be different from the failed one.
- If a column does not exist, replace it with the closest real column from the list below.

{schema_text}

Question: {question}

Failed query:
{bad_sql}

Error message:
{error}

Corrected SQL:"""
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0},
    )
    return clean_sql(response["message"]["content"])