import streamlit as st

from core.charts import auto_chart
from core.database import Database
from core.llm import generate_sql, summarize_result , fix_sql
from core.loader import clean_data, data_quality, get_column_info, load_file
from core.sql_guard import validate_sql

TABLE_NAME = "data"
MAX_RETRIES = 2

st.set_page_config(page_title="Discutez avec vos données", page_icon="💬", layout="wide")
st.title("💬 Discutez avec vos données")


def fmt(number: int) -> str:
    """Format a number the French way: 34 868 instead of 34,868."""
    return f"{number:,}".replace(",", " ")


# ---------- Barre latérale : import ----------
st.sidebar.header("1. Votre jeu de données")
uploaded = st.sidebar.file_uploader(
    "Importez un fichier CSV ou Excel", type=["csv", "xlsx", "xls", "parquet"]
)

if uploaded is not None:
    file_id = (uploaded.name, uploaded.size)
    if st.session_state.get("file_id") != file_id:
        try:
            with st.spinner("Chargement du jeu de données..."):
                df = load_file(uploaded)
                db = Database()
                db.load_dataframe(df, TABLE_NAME)
                st.session_state.update(
                    file_id=file_id, df=df, db=db, messages=[],
                    quality=data_quality(df), cleaning=None,
                )
        except Exception as error:
            st.sidebar.error(f"Impossible de charger le fichier : {error}")

if "db" not in st.session_state:
    st.info("👈 Importez un fichier CSV ou Excel dans la barre latérale pour commencer.")
    st.stop()

df = st.session_state["df"]
db = st.session_state["db"]

st.sidebar.success(f"{fmt(len(df))} lignes × {len(df.columns)} colonnes")
with st.sidebar.expander("Détail des colonnes"):
    info = get_column_info(df).rename(columns={
        "column": "colonne", "type": "type",
        "missing_%": "% manquant", "example": "exemple",
    })
    st.dataframe(info, hide_index=True)

with st.expander("Aperçu des données"):
    st.dataframe(df.head(20))

with st.expander("Qualité des données"):
    report = st.session_state["quality"]
    left, right = st.columns(2)
    left.metric("Lignes en double", fmt(report["duplicate_rows"]))
    right.metric("Cellules manquantes", fmt(report["missing_cells"]))
    if report["outliers"]:
        st.write("Valeurs aberrantes par colonne numérique (règle de l'IQR)")
        ranked = sorted(report["outliers"].items(), key=lambda item: item[1], reverse=True)
        st.dataframe(
            {"colonne": [name for name, _ in ranked],
             "valeurs aberrantes": [count for _, count in ranked]},
            hide_index=True,
        )
    
    if st.session_state.get("cleaning") is None:
        if st.button("Nettoyer les données"):
            cleaned, actions = clean_data(df)
            new_db = Database()
            new_db.load_dataframe(cleaned, TABLE_NAME)
            st.session_state.update(df=cleaned, db=new_db, messages=[],
                                    quality=data_quality(cleaned), cleaning=actions)
            st.rerun()
    else:
        st.write("Opérations effectuées :")
        for action in st.session_state["cleaning"]:
            st.write(f"- {action}")


# ---------- Pipeline ----------
def answer_question(question: str) -> dict:
    """Run the full pipeline and return everything needed to display the answer."""
    entry = {"question": question, "sql": None, "df": None, "fig": None,
             "summary": None, "error": None, "attempts": []}

    # 1. Le modèle écrit la requête SQL
    try:
        sql = generate_sql(question, db.get_schema_text())
    except Exception as error:
        entry["error"] = f"Impossible de joindre le modèle de langage. Ollama est-il lancé ? ({error})"
        return entry

    # 2-3. Contrôle de sécurité puis exécution, avec correction automatique
    for attempt in range(MAX_RETRIES + 1):
        check = validate_sql(sql, [db.table_name], db.get_columns())
        if check.ok:
            try:
                entry["df"] = db.run_query(check.sql)
                entry["sql"] = check.sql
                break
            except Exception as error:
                problem = f"Erreur d'exécution SQL : {error}"
        else:
            problem = f"Requête bloquée par le contrôle de sécurité : {check.message}"

        entry["sql"] = sql
        entry["attempts"].append({"sql": sql, "error": problem})
        if attempt == MAX_RETRIES:
            entry["error"] = problem
            return entry
        try:
            new_sql = fix_sql(question, db.get_schema_text(), sql, problem)
        except Exception as error:
            entry["error"] = f"Impossible de joindre le modèle de langage ({error})"
            return entry
        if new_sql.strip() == sql.strip():
            entry["error"] = problem
            return entry
        sql = new_sql

    # 4. Graphique et résumé
    entry["fig"] = auto_chart(entry["df"])
    try:
        entry["summary"] = summarize_result(question, entry["df"])
    except Exception as error:
        entry["summary"] = f"(Résumé indisponible : {error})"
    return entry


def render_entry(entry: dict, key: int) -> None:
    """Display one assistant answer."""
    if entry["sql"]:
        with st.expander("Requête SQL générée"):
            st.code(entry["sql"], language="sql")
    if entry["attempts"]:
        with st.expander(f"Corrections automatiques ({len(entry['attempts'])})"):
            for number, attempt in enumerate(entry["attempts"], 1):
                st.write(f"Tentative {number} : {attempt['error']}")
                st.code(attempt["sql"], language="sql")
    if entry["error"]:
        st.error(entry["error"])
        return
    if entry["summary"]:
        st.markdown(entry["summary"])
    st.dataframe(entry["df"])
    if entry["fig"] is not None:
        st.plotly_chart(entry["fig"], key=f"chart_{key}")


# ---------- Discussion ----------
st.subheader("2. Posez une question")

if "messages" not in st.session_state:
    st.session_state["messages"] = []

for i, entry in enumerate(st.session_state["messages"]):
    with st.chat_message("user"):
        st.write(entry["question"])
    with st.chat_message("assistant"):
        render_entry(entry, i)

question = st.chat_input("Posez une question sur vos données...")
if question:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        with st.spinner("Réflexion en cours..."):
            entry = answer_question(question)
        st.session_state["messages"].append(entry)
        render_entry(entry, len(st.session_state["messages"]) - 1)