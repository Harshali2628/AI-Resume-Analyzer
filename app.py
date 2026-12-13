import time

import streamlit as st

from utils.charts import show_gauge, show_pie
from utils.gemini_helper import AnalysisError, analyze_resume
from utils.pdf_reader import extract_text_from_pdf
from utils.report_generator import create_pdf
from utils.ui import show_resume_status


st.set_page_config(
    page_title="AI Resume Analyzer",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded"
)


def load_css():
    with open("style.css") as f:
        st.markdown(
            f"<style>{f.read()}</style>",
            unsafe_allow_html=True
        )


load_css()

st.sidebar.title("📄 AI Resume Analyzer")

st.sidebar.markdown("---")

st.sidebar.info(
"""
### Features

✅ ATS Score (10 weighted criteria)

✅ RAG: semantic evidence retrieval

✅ Skill Gap Analysis

✅ Resume Suggestions

✅ Interview Questions
"""
)

st.sidebar.markdown("---")

st.sidebar.success("🤖 Powered by Gemini AI + ChromaDB")

st.sidebar.info(
"""
📌 Version : 2.0

👩‍💻 Developer:
Harshali Panchal
"""
)

st.title("📄 AI Resume Analyzer")

st.caption(
    "Analyze your resume against any Job Description using "
    "semantic retrieval (RAG) and Gemini AI."
)

st.divider()

col1, col2 = st.columns(2)

with col1:

    uploaded_file = st.file_uploader(
        "📂 Upload Resume",
        type=["pdf"]
    )

with col2:

    job_description = st.text_area(
        "📝 Paste Job Description",
        height=250
    )

# Clear an old report when a different resume is uploaded.
file_id = (uploaded_file.name, uploaded_file.size) if uploaded_file else None
if st.session_state.get("file_id") != file_id:
    st.session_state["file_id"] = file_id
    st.session_state.pop("result", None)

if uploaded_file is not None and job_description:

    analyze = st.button(
        "🚀 Analyze Resume",
        use_container_width=True
    )

    if analyze:

        try:
            resume_text = extract_text_from_pdf(uploaded_file)

            with st.spinner(
                "🤖 Indexing resume and analyzing with Gemini "
                "(first run also loads the embedding model)..."
            ):
                start = time.perf_counter()
                st.session_state["result"] = analyze_resume(
                    resume_text,
                    job_description
                )
                st.session_state["elapsed"] = time.perf_counter() - start

        except AnalysisError as error:
            st.session_state.pop("result", None)
            st.error(f"❌ {error}")

# The report is rendered from session_state, so it survives reruns
# (for example when the download button is clicked).
result = st.session_state.get("result")

if result:

    st.success("✅ Analysis Completed Successfully!")

    with st.container():

        st.markdown("## 📋 Analysis Report")

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                "🎯 ATS Score",
                f"{result['ats_score']}%"
            )

        with col2:
            st.metric(
                "💼 Matching Skills",
                len(result["matching_skills"])
            )

        with col3:
            st.metric(
                "⚠ Missing Skills",
                len(result["missing_skills"])
            )

        with col4:
            st.metric(
                "🧩 Chunks Indexed",
                result["chunk_count"]
            )

        st.caption(
            f"Analysis time: {st.session_state.get('elapsed', 0):.1f}s"
        )

        st.progress(result["ats_score"] / 100)

        chart1, chart2 = st.columns(2)

        with chart1:
            show_gauge(result["ats_score"])

        with chart2:
            show_pie(
                len(result["matching_skills"]),
                len(result["missing_skills"])
            )

        show_resume_status(result["ats_score"])

        with st.expander("📊 Score Breakdown (10 weighted criteria)", expanded=True):

            for item in result["criteria"]:
                st.markdown(
                    f"**{item['name']}** — {item['score']:.0f}/10 "
                    f"(weight {item['weight']})"
                )
                st.progress(item["score"] / 10)
                st.caption(item["reason"])

        with st.expander("🔎 Retrieved Evidence (RAG)"):

            st.caption(
                "For each job requirement, the most similar resume chunks "
                "found in ChromaDB. Only this evidence is sent to Gemini."
            )

            for entry in result["retrieved"]:
                st.markdown(f"**{entry['requirement']}**")
                for match in entry["matches"]:
                    st.write(
                        f"• similarity `{match['similarity']}` — "
                        f"{match['text'][:200]}"
                    )

        with st.expander("✅ Matching Skills", expanded=True):

            for skill in result["matching_skills"]:
                st.success(skill)

        with st.expander("❌ Missing Skills", expanded=True):

            for skill in result["missing_skills"]:
                st.error(skill)

        with st.expander("💪 Strengths"):

            for item in result["strengths"]:
                st.success(item)

        with st.expander("⚠ Weaknesses"):

            for item in result["weaknesses"]:
                st.warning(item)

        with st.expander("💡 Suggestions"):

            for item in result["suggestions"]:
                st.info(item)

        with st.expander("🎤 Interview Questions"):

            for question in result["interview_questions"]:
                st.write("✅", question)

        pdf_file = create_pdf(result)

        with open(pdf_file, "rb") as file:

            st.download_button(
                label="📥 Download PDF Report",
                data=file,
                file_name="Resume_Analysis_Report.pdf",
                mime="application/pdf"
            )

        st.divider()

        st.markdown(
            """
            <center>
                <b>AI Resume Analyzer</b><br>
                Developed by <b>Harshali Panchal</b><br>
                Powered by Gemini AI | ChromaDB | Streamlit | Python
            </center>
            """,
            unsafe_allow_html=True
        )
