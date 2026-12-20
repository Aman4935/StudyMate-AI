# StudyMate

A local study assistant with page citations, an exportable study guide, quizzes, flashcards and a personal review schedule. It runs as a Python application with a browser interface. The included eight-page machine learning guide makes it possible to try every core feature before adding your own files.

## Start on Windows

1. Install [Python](https://www.python.org/downloads/) if needed. Python 3.12 is recommended. Enable the Python launcher or add Python to PATH during setup.
2. Extract the entire ZIP into a writable folder, such as Documents. Open the extracted StudyMate folder.
3. Double-click **Start-StudyMate.bat**. On the first launch, keep the computer online while the Python packages install.
4. Open [StudyMate on this computer](http://127.0.0.1:8765) if the browser does not open automatically. Leave the terminal open while you study. Press Ctrl+C to stop.

If Windows opens the script in an editor, open a terminal in the extracted folder and run `py -3 start.py` or `python start.py`.

## Start on macOS or Linux

In the extracted folder, run the following command with Python 3.10 or later.

```sh
python3 start.py
```

The launcher creates a local .venv and installs requirements there. On Linux, install the venv package for your Python version if your distribution packages it separately. If you prefer to manage dependencies yourself, create a virtual environment, run `python -m pip install -r requirements.txt` inside it and start with `python app.py`.

## First five minutes

1. Click **How do precision and recall differ?** Open a **Page 4** reference to see the underlying text highlighted.
2. Open **Study guide**. Switch between three lengths and export the notes as Markdown.
3. Choose **Practice**, start a five-question quiz and try a flashcard. Each quiz answer and card rating saves immediately. An unfinished question does not count.
4. Open **Progress** and select **Review** beside a topic. Missed cards become due after ten minutes. Each consecutive success increases the interval from one day to two, four, eight, sixteen and finally thirty days.
5. Choose **Add sources** to select one or more PDFs, UTF-8 text files or Markdown notes. Uploading personal files deselects the sample. Check the sidebar boxes to search across sources or study one file at a time.

Click a file name to read its extracted text. Page numbers refer to physical PDF pages counted from one. Plain text and Markdown use numbered sections. Each question is searched independently. Include the subject in follow-up questions. History shows the most recent twelve questions for the current set of files.

## Optional local models

The default mode uses sentence excerpts from your own sources. For semantic retrieval or generated explanations, install [Ollama](https://ollama.com/download), start it and download either or both of the following models in a separate terminal. Model files require additional disk space and memory.

```sh
ollama pull nomic-embed-text
ollama pull qwen2.5:3b
```

In StudyMate, open **Settings**, select **Refresh models**, select the features you want and save. The first embedding query may take longer because it indexes the selected material. A change of source selection can trigger a new index.

- **Semantic search** blends local embeddings with word and character similarity.
- **AI explanations** passes retrieved passages to the local chat model. Every accepted claim must include a valid source number and a verbatim quote from that passage. This verifies where the quote came from. A generated interpretation can still be wrong. Check the citation before relying on it.
- If a model request fails, StudyMate shows a message and falls back to the local search or excerpts. Insufficient evidence can produce an empty answer.

For other locally installed model names set STUDYMATE_CHAT_MODEL and STUDYMATE_EMBED_MODEL before launching. The adapters use Ollama on 127.0.0.1 port 11434. See the [chat API](https://docs.ollama.com/api/chat), [embedding API](https://docs.ollama.com/api/embed) and [structured output guide](https://docs.ollama.com/capabilities/structured-outputs).

## Scans and storage

- To read scanned pages, install [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) with English language data. Ensure `tesseract --version` works in a new terminal, restart the app, and enable English OCR before uploading. OCR runs only on pages with very little selectable text. To rerun OCR on an existing file, remove it first or use a new OCR-processed PDF. Removing a file also deletes its history and practice results.
- Limits are 20 MB, 350 pages or sections and one million extracted characters per document. The local workspace holds roughly four million characters including indexing metadata. Split large books by chapter. Password-protected PDFs need an unlocked copy.
- StudyMate is intended for one person on one computer. The application stores extracted text, up to 100 recent questions and responses, practice data and scores in `data/study.sqlite3`. It does not save additional copies of the uploaded files. Browser storage holds source selections and model preferences.
- To back up progress, close StudyMate and copy the data folder. Keep personal notes and the database out of your public repository. The included .gitignore excludes the local database and virtual environment.
- Set STUDYMATE_HOME to choose a different storage folder or STUDYMATE_PORT to change the port. Set STUDYMATE_BROWSER to 0 to skip opening a browser automatically.

## How the ML works

| Component | Implementation |
| --- | --- |
| Document processing | pypdf with optional PDFium rendering and Tesseract OCR. Overlapping groups of sentences stay within one page. |
| Search | A cached scikit-learn index combines word unigrams and bigrams with character TF-IDF features of length three to five. Cosine scores rank passages, with one result per page. |
| Study guide | Sentence relevance to the page centroid and title, followed by a redundancy penalty using maximal marginal relevance. Brief, standard and detailed guides target up to 5, 8 and 16 sentences. |
| Practice | Definition patterns and term weights identify missing words or phrases. Distractors come from other concepts. Short documents can produce typed answers. |
| Personalisation | A spaced review schedule prioritises due material. New learners use smoothed past performance. After 24 recorded outcomes with at least four successes and four misses in the selected sources, standardised logistic regression estimates the risk of forgetting. |
| Persistence | SQLite foreign keys connect each outcome to a challenge. Repeating a submission for the same challenge does not count twice. |

The model reconstructs each feature vector **before** updating the learner’s history with that answer. Features include earlier card and topic scores, prior attempt count, prior streak, time since review, prior response duration and question type. Flashcard ratings are self-reported. The model is a ranking aid and its predictions have not been independently calibrated.

## Reproduce the retrieval benchmark

After running the launcher, use the virtual environment in the project folder.

**Windows**

```powershell
.\.venv\Scripts\python.exe evaluate.py
```

**macOS or Linux**

```sh
.venv/bin/python evaluate.py
```

The script reads the included PDF and 24 manually written question and page pairs in `samples/questions.csv`. It prints incorrect first results as well as aggregate metrics. The evaluation runs separately from your personal database.

| Retrieval method | Hit@1 | Hit@3 | MRR@3 |
| --- | ---: | ---: | ---: |
| Word TF-IDF | 22/24 | 24/24 | 0.951 |
| Word and character TF-IDF | 24/24 | 24/24 | 1.000 |

Hit@1 and Hit@3 count questions with the labelled page in the first result or first three results. MRR@3 averages the reciprocal of the first correct rank, assigning zero for a miss. Two word-only misses involved “overfit” versus “overfitting” and “standardising” versus “standardization”. Some queries deliberately include spelling variations.

This small development set uses a single eight-page document. It measures page ranking only. It does not establish performance on unseen textbooks, answer correctness, quiz quality or retention gains. For stronger portfolio evidence, independently label new questions on unfamiliar PDFs, freeze the labels, keep the evaluation separate from tuning and inspect failures.

Use `--pdf path/to/notes.pdf --labels path/to/labels.csv` to evaluate a different PDF. The CSV must have columns named `page,question` with one correct page per question. Add `--semantic` when the local embedding model is ready.

## Source map

- `app.py` serves the browser interface and API using FastAPI and Uvicorn.
- `studymate/documents.py` extracts and cleans text.
- `studymate/search.py` ranks evidence, selects excerpts and prepares study guides.
- `studymate/models.py` integrates optional local Ollama models.
- `studymate/practice.py` builds challenges, grades attempts and prioritises review.
- `studymate/storage.py` manages the database and sample document.
- `web/` contains HTML, CSS, JavaScript and original SVG illustrations. No Node build step is needed.

## Limitations

The default search depends on shared words and spelling patterns. It can miss paraphrases or show a related passage that does not answer the question. English prose works best. Complex page layouts, tables, formulae and scanned handwriting can produce incorrect reading order or incomplete text. Automatically selected terms can occasionally make a question ambiguous. Review the original sentence after answering.
