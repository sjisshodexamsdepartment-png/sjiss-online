
SJISS - Eldoret Assessments Management System (Render-ready)

Files:
- app.py
- database.db (initialized with admin and sample teacher)
- templates/
- static/
- requirements.txt
- Procfile
- runtime.txt

Admin credentials (initial):
- Username: sjiss@2026
- Password: sjiss@2026

Sample teacher:
- Username: teacher1
- Password: teacher1

How to deploy on Render:
1. Create a GitHub repository and push this project folder to it.
2. Sign in to Render.com and click New -> Web Service.
3. Connect your GitHub repo, select the repository.
4. For Environment, choose Python 3.
5. Start command (if asked): gunicorn app:app
6. Deploy. After build, your app will be live on a Render URL.

How to run locally (Windows):
1. python -m venv venv
2. venv\Scripts\activate
3. pip install -r requirements.txt
4. python app.py
5. Open http://127.0.0.1:5000

Security:
- Passwords are stored hashed using werkzeug.security.generate_password_hash.
- For production, set environment variable BRIGHTSTARS_SECRET to a strong secret.
