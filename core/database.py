"""
database.py
DuckDB part: load the DataFrame as a SQL table and run queries on it.
"""

import duckdb
import pandas as pd


class Database:
    """In-memory DuckDB database holding one table."""

    def __init__(self):
        self.con = duckdb.connect(":memory:")
        self.table_name = "data"

    def load_dataframe(self, df: pd.DataFrame, table_name: str = "data") -> None:
        """Load a DataFrame into DuckDB as a real table."""
        self.table_name = table_name
        self.con.register("_tmp_df", df)
        self.con.execute(
            f'CREATE OR REPLACE TABLE "{table_name}" AS SELECT * FROM _tmp_df'
        )
        self.con.unregister("_tmp_df")

    def run_query(self, sql: str) -> pd.DataFrame:
        """Run a SQL query and return the result as a DataFrame.

        Errors are not caught here: the caller decides how to show them
        (and later the agent will use them to retry).
        """
        return self.con.execute(sql).df()

    def get_columns(self) -> list:
        """Return the list of column names of the table."""
        info = self.con.execute(f'DESCRIBE "{self.table_name}"').df()
        return info["column_name"].tolist()

    def get_schema_text(self) -> str:
        """Describe the table for the language model: name, type, example."""
        info = self.con.execute(f'DESCRIBE "{self.table_name}"').df()
        sample = self.con.execute(
            f'SELECT * FROM "{self.table_name}" LIMIT 1'
        ).df()

        lines = [f'Table "{self.table_name}" with these columns:']
        for _, row in info.iterrows():
            col, col_type = row["column_name"], row["column_type"]
            example = sample[col].iloc[0] if len(sample) else ""
            lines.append(f"- {col} ({col_type}), example: {example}")
        return "\n".join(lines)