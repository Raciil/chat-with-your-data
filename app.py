"""
app.py
Streamlit interface: upload a dataset, ask questions, get SQL, table, chart, summary.
"""

import streamlit as st

from core.charts import auto_chart
from core.database import Database
from core.llm import generate_sql, summarize_result
from core.loader import data_quality, get_column_info, load_file
from core.sql_guard import validate_sql

TABLE_NAME = "data"

st.set_page_config(page_title="Chat with your data", page_icon="💬", layout="wide")
st.title("💬 Chat with your data")


# ---------- Sidebar: upload ----------
st.sidebar.header("1. Your dataset")
uploaded = st.sidebar.file_uploader(
    "Upload a CSV or Excel file", type=["csv", "xlsx", "xls", "parquet"]
)

if uploaded is not None:
    file_id = (uploaded.name, uploaded.size)
    if st.session_state.get("file_id") != file_id:
        try:
            with st.spinner("Loading the dataset..."):
                df = load_file(uploaded)
                db = Database()
                db.load_dataframe(df, TABLE_NAME)
                st.session_state.update(file_id=file_id, df=df, db=db, messages=[],quality=data_quality(df))
        except Exception as error:
            st.sidebar.error(f"Could not load the file: {error}")

if "db" not in st.session_state:
    st.info("👈 Upload a CSV or Excel file in the sidebar to start.")
    st.stop()

df = st.session_state["df"]
db = st.session_state["db"]

st.sidebar.success(f"{len(df):,} rows × {len(df.columns)} columns")
with st.sidebar.expander("Column details"):
    st.dataframe(get_column_info(df), hide_index=True)

with st.expander("Preview of the data"):
    st.dataframe(df.head(20))

with st.expander("Data quality"):
    report = st.session_state["quality"]
    left, right = st.columns(2)
    left.metric("Duplicate rows", f"{report['duplicate_rows']:,}")
    right.metric("Missing cells", f"{report['missing_cells']:,}")
    if report["outliers"]:
        st.write("Outliers per numeric column (IQR rule)")
        ranked = sorted(report["outliers"].items(), key=lambda item: item[1], reverse=True)
        st.dataframe(
            {"column": [name for name, _ in ranked], "outliers": [count for _, count in ranked]},
            hide_index=True,
        )


# ---------- Pipeline ----------
def answer_question(question: str) -> dict:
    """Run the full pipeline and return everything needed to display the answer."""
    entry = {"question": question, "sql": None, "df": None,
             "fig": None, "summary": None, "error": None}

    # 1. The model writes the SQL
    try:
        raw_sql = generate_sql(question, db.get_schema_text())
    except Exception as error:
        entry["error"] = f"Could not reach the language model. Is Ollama running? ({error})"
        return entry
    entry["sql"] = raw_sql

    # 2. Security check
    check = validate_sql(raw_sql, [db.table_name], db.get_columns())
    if not check.ok:
        entry["error"] = f"Query blocked by the security check: {check.message}"
        return entry
    entry["sql"] = check.sql

    # 3. Execute
    try:
        result = db.run_query(check.sql)
    except Exception as error:
        entry["error"] = f"SQL execution error: {error}"
        return entry
    entry["df"] = result

    # 4. Chart and summary
    entry["fig"] = auto_chart(result)
    try:
        entry["summary"] = summarize_result(question, result)
    except Exception as error:
        entry["summary"] = f"(Summary unavailable: {error})"
    return entry


def render_entry(entry: dict, key: int) -> None:
    """Display one assistant answer."""
    if entry["sql"]:
        with st.expander("Generated SQL query"):
            st.code(entry["sql"], language="sql")
    if entry["error"]:
        st.error(entry["error"])
        return
    if entry["summary"]:
        st.markdown(entry["summary"])
    st.dataframe(entry["df"])
    if entry["fig"] is not None:
        st.plotly_chart(entry["fig"], key=f"chart_{key}")


# ---------- Chat ----------
st.subheader("2. Ask a question")

if "messages" not in st.session_state:
    st.session_state["messages"] = []

for i, entry in enumerate(st.session_state["messages"]):
    with st.chat_message("user"):
        st.write(entry["question"])
    with st.chat_message("assistant"):
        render_entry(entry, i)

question = st.chat_input("Ask a question about your data...")
if question:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            entry = answer_question(question)
        st.session_state["messages"].append(entry)
        render_entry(entry, len(st.session_state["messages"]) - 1)