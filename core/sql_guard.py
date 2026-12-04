"""
sql_guard.py
Security check: validate the SQL written by the model before executing it.
"""

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

MAX_ROWS = 1000

# Statement types that modify data or the database (second safety layer)
_BLOCKED_NAMES = [
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "AlterTable",
    "Command", "Merge", "Copy", "Pragma", "Attach", "Detach", "Set",
    "TruncateTable", "Use", "Transaction", "Commit", "Rollback", "Install",
]
BLOCKED_NODES = tuple(getattr(exp, n) for n in _BLOCKED_NAMES if hasattr(exp, n))

# DuckDB functions that can read files or the system
BLOCKED_FUNCTIONS = {"glob", "getenv", "query", "query_table", "sniff_csv"}
BLOCKED_PREFIXES = ("read_", "parquet_", "duckdb_", "iceberg_", "delta_")


@dataclass
class ValidationResult:
    ok: bool
    message: str
    sql: str


def _reject(message: str) -> ValidationResult:
    return ValidationResult(ok=False, message=message, sql="")


def _function_name(node) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return node.sql_name().lower()


def validate_sql(sql: str, allowed_tables: list, allowed_columns: list) -> ValidationResult:
    """Check that the SQL is a safe, single SELECT on known tables and columns."""
    if not sql or not sql.strip():
        return _reject("The query is empty.")

    # 1. Parse: exactly one statement
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except ParseError as error:
        return _reject(f"The query is not valid SQL: {error}")

    if len(statements) != 1:
        return _reject("Only one SQL statement is allowed.")
    tree = statements[0]

    # 2. Must be a SELECT
    if not isinstance(tree, (exp.Select, exp.Union)):
        return _reject("Only SELECT queries are allowed.")
    if tree.find(*BLOCKED_NODES):
        return _reject("The query contains a forbidden operation.")

    # 3. Only known tables (this also blocks read_csv(...) and similar)
    tables = {t.lower() for t in allowed_tables}
    cte_names = {cte.alias.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            return _reject("Table functions are not allowed.")
        name = table.name.lower()
        if name not in tables and name not in cte_names:
            return _reject(f"Unknown table: '{table.name}'.")

    # 4. No dangerous functions
    for func in tree.find_all(exp.Func):
        name = _function_name(func)
        if name in BLOCKED_FUNCTIONS or name.startswith(BLOCKED_PREFIXES):
            return _reject(f"Function not allowed: '{name}'.")

    # 5. Only known columns (or aliases defined in the query)
    columns = {c.lower() for c in allowed_columns}
    aliases = {a.alias.lower() for a in tree.find_all(exp.Alias) if a.alias}
    for column in tree.find_all(exp.Column):
        if isinstance(column.this, exp.Star):
            continue
        name = column.name.lower()
        if name not in columns and name not in aliases:
            return _reject(f"Unknown column: '{column.name}'.")

    # 6. Add a row limit if there is none
    if isinstance(tree, exp.Select) and not tree.args.get("limit"):
        tree = tree.limit(MAX_ROWS)

    return ValidationResult(ok=True, message="OK", sql=tree.sql(dialect="duckdb"))