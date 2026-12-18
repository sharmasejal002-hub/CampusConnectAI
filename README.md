# CampusConnect AI (Flask + MySQL)

College helpdesk chatbot with FAQ matching, student accounts, chat logging, feedback, notices, unanswered-question tracking and admin FAQ management.

## Protect your existing database
This app is configured for your existing `campusconnect_ai` database and its existing tables. It does not drop, truncate or recreate them. Keep your existing 39 FAQs, 51 chat logs and 11 feedback records. You do not need to run `database.sql` because your tables already exist.

## Windows PowerShell setup
Open PowerShell in the extracted project folder and run:
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```
Enter your MySQL connection details in `.env`. Keep this file private and set a long random `FLASK_SECRET_KEY`.

Generate an admin password hash:
```powershell
python create_admin.py
```
Copy the two generated lines into `.env`, then start:
```powershell
python app.py
```
Open `http://127.0.0.1:5000`. Admin login: `http://127.0.0.1:5000/admin/login`.

## GitHub
Commit `.env.example`, never `.env`. Verify `.env` is ignored before pushing.

## Production
This is a project foundation. Add CSRF protection, rate limiting, secure cookie settings, database migrations and production WSGI hosting before public deployment.
