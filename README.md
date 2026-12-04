# Chat with your data

A conversational data-analysis app: upload a CSV or Excel file, ask questions in natural language, and get the generated SQL, a result table, an interactive chart, and a short written summary. Everything runs **locally** with a quantized small language model (SLM).

> Project level: **Version 2, conversational application** (Text-to-SQL with DuckDB + Streamlit + Ollama).

## How it works

```
Upload file → pandas (clean) → DuckDB (SQL table)
                                    ↑
Question → SLM writes SQL → security check → DuckDB runs it
                                    ↓
                  table + Plotly chart + text summary
```

The model never reads the data itself. It only sees the table schema (column names, types, one example row) and the question, and writes a SQL query. DuckDB computes the result, so the numbers are always exact.

## Features

- Import a dataset (CSV, Excel, parquet)
- Ask questions in natural language (English, French, ...)
- Automatic translation to a DuckDB SQL query
- Security validation before execution (SELECT only, known columns)
- Display of the generated query, the result table, an automatic interactive chart, and a short summary written by the SLM
- Works on any dataset: nothing in the code is specific to one file

## Tech stack

| Tool | Role |
|---|---|
| Streamlit | web interface |
| pandas | reading and cleaning files |
| DuckDB | SQL engine |
| Ollama + Qwen2.5-Coder 3B (4-bit quantized) | local language model |
| sqlglot | SQL parsing and validation |
| Plotly | interactive charts |

## Installation

**Requirements:** Python 3.10+, [Ollama](https://ollama.com), Git.

```bash
git clone https://github.com/Raciil/chat-with-your-data.git
cd chat-with-your-data

python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Mac / Linux

pip install -r requirements.txt

ollama pull qwen2.5-coder:3b
```

## Run

Make sure Ollama is running, then:

```bash
streamlit run app.py
```

The app opens at `http://localhost:8501`. Upload a file and start asking questions.

## Example dataset

Developed and tested on the French communes dataset from data.gouv.fr
("Liste des communes de France: code INSEE, codes postaux, EPCI, population, superficie, 62 indicateurs", 34,868 rows, 62 columns).
The `data/` folder is not versioned: download the file and place it there, or simply upload any CSV/Excel file in the app.

Example questions:
- What are the 5 most populated communes?
- What is the total population per region?
- Which departments have the highest average altitude?

## Project structure

```
chat-with-your-data/
├── app.py                # Streamlit interface, connects all the modules
├── requirements.txt
├── core/
│   ├── loader.py         # read and clean CSV / Excel / parquet (pandas)
│   ├── database.py       # DuckDB table, query execution, schema description
│   ├── llm.py            # prompt building and SQL generation (Ollama)
│   ├── sql_guard.py      # SQL security validation
│   └── charts.py         # automatic chart selection (Plotly)
├── data/                 # local datasets (not versioned)
├── notebooks/            # data exploration
└── tests/                # test questions
```

## Security

Generated SQL is never executed blindly. Before execution it must be a single `SELECT` statement, with no data-modifying keywords, and refer only to existing columns.

## Authors

- Mouadh Sassi
- Mohamed Racil Tounsy

Course project, applied AI for data analysis.
