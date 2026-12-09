# CareerPilot AI

A Streamlit career workspace with sample job listings and a local application dashboard.

## Start the app

Run these commands from the project folder:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m streamlit run app.py

## Workflow

1. **Application Dashboard** shows the application pipeline, upcoming and overdue follow-ups, and searchable application history.
2. **Job Discovery** supports PDF, DOCX, TXT, and pasted resume text. Enter search preferences and use Search Jobs to browse sample listings.
3. **Job Matching** shows a score, qualifications, and skill gaps. Use the keyword search baseline for comparison.
4. **CV Tailoring** shows the source text used in each section. Select and approve sections, then select Download Resume to export a formatted HTML file. Open it in a browser to print it or save it as a PDF through the browser's print dialog. To control the layout, use section headings on separate lines and write organization entries as Organization | Location | Role or Degree | Dates, followed by hyphen-prefixed accomplishments. An optional Contact section supplies the email and phone number.
5. **Interview Preparation** supports a sourced question bank and STAR practice.

Application records and interview questions use the SQLite database in the project folder. The active browser session holds the resume and search results. Follow-up reminders appear in the dashboard.

## Backend integration

- The search adapter is search_jobs(profile, query) in services.py. It currently returns sample listings. A live provider can use the fields demonstrated in SAMPLE_JOBS.
- match_job(job, profile) returns the score, skills, qualifications, and reason. draft_sections(profile, job) returns each draft with the supporting source lines.
- records(kind) and save_record(kind, row) handle local data. A shared backend should scope these records to the authenticated user.
