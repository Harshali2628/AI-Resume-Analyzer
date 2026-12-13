# AI Resume Analyzer

An AI-powered resume analysis tool that compares a resume against a job description using a **RAG (Retrieval-Augmented Generation)** pipeline. It gives an ATS score, matching and missing skills, visual charts, and a downloadable PDF report.

## Features

- **PDF resume parsing** – upload a resume and extract its text
- **RAG-based matching** – semantic search finds the resume sections most relevant to each job requirement
- **10-criteria ATS scoring** – Gemini scores each criterion, and the final weighted ATS score is calculated in code (not by the LLM) for consistency
- **Matching and missing skills** – see what you already cover and what the job asks for that you lack
- **Interactive charts** – Plotly visualisations of the score breakdown
- **PDF report** – download the full analysis
- **Fast** – complete analysis in about 15-20 seconds

## How It Works

```
Resume PDF ──► Text extraction ──► Chunking (400 chars, 80 overlap)
                                          │
                                          ▼
                          Embeddings (all-MiniLM-L6-v2)
                                          │
                                          ▼
                                  ChromaDB (vector store)
                                          │
Job description ──► Requirements ──► Top 3 relevant chunks per requirement
                                          │
                                          ▼
                          Gemini scores 10 weighted criteria
                                          │
                                          ▼
              Final ATS score (computed in code) + skills gap + charts + PDF
```

1. The resume PDF is parsed and split into **400-character chunks with 80-character overlap**.
2. Each chunk is embedded using **Sentence-Transformers (`all-MiniLM-L6-v2`)** and stored in **ChromaDB**.
3. For every job requirement, the **top 3 most similar chunks** are retrieved.
4. **Gemini** evaluates the retrieved evidence against **10 weighted criteria**.
5. The final ATS score is computed in code from those weighted criteria scores.
6. Results are shown in the Streamlit UI with Plotly charts and can be exported as a PDF.

## Tech Stack

| Area | Tools |
|---|---|
| Language | Python |
| UI | Streamlit |
| LLM | Google Gemini API |
| Embeddings | Sentence-Transformers (all-MiniLM-L6-v2) |
| Vector DB | ChromaDB |
| Visualisation | Plotly |
| Reporting | ReportLab |
| Testing | PyTest |

## Project Structure

> Update this section to match your actual folders and files.

```
AI-Resume-Analyzer/
├── app.py                # Streamlit app
├── requirements.txt
├── .env.example
├── src/
│   ├── parser.py         # PDF parsing
│   ├── chunker.py        # Text chunking
│   ├── embedder.py       # Embeddings + ChromaDB
│   ├── scorer.py         # Gemini scoring + ATS calculation
│   └── report.py         # PDF report generation
└── tests/
```

## Setup

**1. Clone the repo**
```bash
git clone https://github.com/<your-username>/AI-Resume-Analyzer.git
cd AI-Resume-Analyzer
```

**2. Create a virtual environment and install dependencies**
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

**3. Add your Gemini API key**

Create a `.env` file in the project root:
```
GEMINI_API_KEY=your_api_key_here
```

**4. Run the app**
```bash
streamlit run app.py
```

## Running Tests

```bash
pytest
```

The tests use a fake embedder and a mocked Gemini client, so they run offline and don't need an API key.

## Live Demo

[https://ai-resume-analyzer-wrus4aprm3y2lf4kzi5k3t.streamlit.app/]

## Future Improvements

- Support for DOCX resumes
- Multiple job descriptions compared at once
- Resume rewrite suggestions for missing skills

## Author

**Harshali Panchal**
GitHub: [Harshali2628](https://github.com/Harshali2628)