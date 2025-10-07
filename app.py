from flask import Flask, g, render_template, request, redirect, url_for, session, flash, send_file
import sqlite3, os
from functools import wraps
from datetime import datetime
import pandas as pd
from werkzeug.security import generate_password_hash, check_password_hash

APP_SECRET = os.environ.get('BRIGHTSTARS_SECRET','change_this_secret')
DB_FILE = os.path.join(os.path.dirname(__file__), 'database.db')

app = Flask(__name__, template_folder='templates', static_folder='static')
app.secret_key = APP_SECRET

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        need_init = not os.path.exists(DB_FILE)
        db = g._database = sqlite3.connect(DB_FILE)
        db.row_factory = sqlite3.Row
        if need_init:
            init_db(db)
    return db

def init_db(db):
    c = db.cursor()
    c.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        username TEXT UNIQUE,
        password_hash TEXT,
        fullname TEXT,
        role TEXT -- 'admin' or 'teacher'
    );
    CREATE TABLE IF NOT EXISTS subjects (
        id INTEGER PRIMARY KEY,
        name TEXT
    );
    CREATE TABLE IF NOT EXISTS teacher_subjects (
        teacher_id INTEGER,
        subject_id INTEGER,
        UNIQUE(teacher_id, subject_id)
    );
    CREATE TABLE IF NOT EXISTS learners (
        id INTEGER PRIMARY KEY,
        name TEXT,
        grade INTEGER
    );
    CREATE TABLE IF NOT EXISTS marks (
        id INTEGER PRIMARY KEY,
        learner_id INTEGER,
        subject_id INTEGER,
        teacher_id INTEGER,
        term TEXT,
        year INTEGER,
        score REAL,
        UNIQUE(learner_id, subject_id, term, year)
    );
    CREATE TABLE IF NOT EXISTS compiled (
        id INTEGER PRIMARY KEY,
        learner_id INTEGER,
        grade_level INTEGER,
        term TEXT,
        year INTEGER,
        total REAL,
        average REAL,
        position INTEGER,
        UNIQUE(learner_id, grade_level, term, year)
    );
    ''')
    # default admin (hashed)
    try:
        admin_pw = generate_password_hash('sjiss@2026')
        c.execute("INSERT OR IGNORE INTO users (username,password_hash,fullname,role) VALUES (?,?,?,?)", ('sjiss@2026',admin_pw,'Administrator','admin'))
    except Exception as e:
        pass
    # sample teacher account (teacher1 / teacher1)
    try:
        t_pw = generate_password_hash('teacher1')
        c.execute("INSERT OR IGNORE INTO users (username,password_hash,fullname,role) VALUES (?,?,?,?)", ('teacher1',t_pw,'Sample Teacher','teacher'))
    except:
        pass
    # default example subjects (leave space for up to 10 subjects)
    default_subs = ['English','Mathematics','Science','Social Studies','Kiswahili']
    for s in default_subs:
        c.execute('INSERT OR IGNORE INTO subjects (name) VALUES (?)',(s,))
    db.commit()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def login_required(role=None):
    def deco(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            if role and session.get('role') != role:
                flash('Access denied')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return wrapped
    return deco

@app.route('/')
def index():
    return render_template('home.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()
        db = get_db(); c = db.cursor()
        c.execute('SELECT id,fullname,role,password_hash FROM users WHERE username=?',(username,))
        row = c.fetchone()
        if row and check_password_hash(row['password_hash'], password):
            session['user_id'] = row['id']
            session['fullname'] = row['fullname']
            session['role'] = row['role']
            session['username'] = username
            flash('Welcome, ' + row['fullname'])
            if row['role']=='admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('teacher_dashboard'))
        else:
            flash('Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# Admin routes (similar to previous)
@app.route('/admin')
@login_required(role='admin')
def admin_dashboard():
    db = get_db(); c = db.cursor()
    c.execute('SELECT COUNT(*) as cnt FROM users WHERE role=?',('teacher',))
    teacher_count = c.fetchone()['cnt']
    c.execute('SELECT COUNT(*) as cnt FROM learners')
    learner_count = c.fetchone()['cnt']
    c.execute('SELECT COUNT(*) as cnt FROM subjects')
    subject_count = c.fetchone()['cnt']
    return render_template('dashboard.html', teacher_count=teacher_count, learner_count=learner_count, subject_count=subject_count)

@app.route('/admin/users', methods=['GET','POST'])
@login_required(role='admin')
def admin_users():
    db = get_db(); c = db.cursor()
    if request.method == 'POST':
        uname = request.form['username']; pw = request.form['password']; fn = request.form['fullname']
        role = request.form.get('role','teacher')
        try:
            pw_hash = generate_password_hash(pw)
            c.execute('INSERT INTO users (username,password_hash,fullname,role) VALUES (?,?,?,?)',(uname,pw_hash,fn,role))
            db.commit(); flash('User added')
        except Exception as e:
            flash('Error: ' + str(e))
    c.execute('SELECT id,username,fullname,role FROM users')
    rows = c.fetchall()
    return render_template('admin_users.html', users=rows)

@app.route('/admin/subjects', methods=['GET','POST'])
@login_required(role='admin')
def admin_subjects():
    db = get_db(); c = db.cursor()
    if request.method == 'POST':
        name = request.form['name']
        c.execute('SELECT COUNT(*) as cnt FROM subjects')
        if c.fetchone()['cnt'] >= 10:
            flash('Maximum of 10 subjects reached. Remove a subject first.')
        else:
            c.execute('INSERT INTO subjects (name) VALUES (?)',(name,))
            db.commit(); flash('Subject added')
    c.execute('SELECT id,name FROM subjects')
    subs = c.fetchall()
    c.execute('SELECT id,username,fullname FROM users WHERE role=?',('teacher',))
    teachers = c.fetchall()
    c.execute('SELECT teacher_id,subject_id FROM teacher_subjects')
    assignments = {(r['teacher_id'],r['subject_id']) for r in c.fetchall()}
    return render_template('admin_subjects.html', subjects=subs, teachers=teachers, assignments=assignments)

@app.route('/admin/assign', methods=['POST'])
@login_required(role='admin')
def admin_assign():
    db = get_db(); c = db.cursor()
    teacher_id = int(request.form['teacher_id']); subject_id = int(request.form['subject_id']); action = request.form['action']
    if action == 'add':
        try:
            c.execute('INSERT INTO teacher_subjects (teacher_id,subject_id) VALUES (?,?)',(teacher_id,subject_id)); db.commit(); flash('Assigned')
        except:
            flash('Already assigned')
    else:
        c.execute('DELETE FROM teacher_subjects WHERE teacher_id=? AND subject_id=?',(teacher_id,subject_id)); db.commit(); flash('Removed')
    return redirect(url_for('admin_subjects'))

@app.route('/admin/learners', methods=['GET','POST'])
@login_required(role='admin')
def admin_learners():
    db = get_db(); c = db.cursor()
    if request.method == 'POST':
        name = request.form['name']; grade = int(request.form['grade'])
        c.execute('INSERT INTO learners (name,grade) VALUES (?,?)',(name,grade)); db.commit(); flash('Learner added')
    c.execute('SELECT id,name,grade FROM learners ORDER BY grade,name')
    learners = c.fetchall()
    return render_template('admin_learners.html', learners=learners)

@app.route('/admin/compile', methods=['POST'])
@login_required(role='admin')
def admin_compile():
    grade_level = int(request.form['grade_level']); term = request.form['term']; year = int(request.form['year'])
    db = get_db(); c = db.cursor()
    c.execute('SELECT id,name FROM learners WHERE grade=?',(grade_level,))
    learners = c.fetchall(); data = []
    for L in learners:
        lid = L['id']
        c.execute('SELECT score FROM marks WHERE learner_id=? AND term=? AND year=?',(lid,term,year))
        scores = [r['score'] for r in c.fetchall()]
        if scores:
            total = sum(scores); avg = total/len(scores)
        else:
            total=0; avg=0
        data.append((lid,L['name'],total,avg))
    data_sorted = sorted(data, key=lambda x: x[3], reverse=True)
    c.execute('DELETE FROM compiled WHERE grade_level=? AND term=? AND year=?',(grade_level,term,year))
    pos = 1
    for lid,name,total,avg in data_sorted:
        c.execute('INSERT INTO compiled (learner_id,grade_level,term,year,total,average,position) VALUES (?,?,?,?,?,?,?)',(lid,grade_level,term,year,total,avg,pos)); pos += 1
    db.commit(); flash('Compiled')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/results')
@login_required(role='admin')
def admin_results():
    grade_level = request.args.get('grade', type=int, default=1)
    term = request.args.get('term', default='Term 1')
    year = request.args.get('year', type=int, default=datetime.now().year)
    db = get_db(); c = db.cursor()
    c.execute('SELECT position, learner_id, total, average FROM compiled WHERE grade_level=? AND term=? AND year=? ORDER BY position',(grade_level,term,year))
    rows = c.fetchall(); detailed = []
    for r in rows:
        c.execute('SELECT name,grade FROM learners WHERE id=?',(r['learner_id'],))
        L = c.fetchone()
        detailed.append({'position':r['position'],'learner_id':r['learner_id'],'name':L['name'],'grade':L['grade'],'total':r['total'],'average':r['average']})
    return render_template('admin_results.html', results=detailed, grade=grade_level, term=term, year=year)

@app.route('/admin/export_excel')
@login_required(role='admin')
def admin_export_excel():
    grade_level = request.args.get('grade', type=int, default=1)
    term = request.args.get('term', default='Term 1')
    year = request.args.get('year', type=int, default=datetime.now().year)
    db = get_db(); c = db.cursor()
    c.execute('SELECT position, learner_id, total, average FROM compiled WHERE grade_level=? AND term=? AND year=? ORDER BY position',(grade_level,term,year))
    rows = c.fetchall(); data = []
    for r in rows:
        c.execute('SELECT name FROM learners WHERE id=?',(r['learner_id'],))
        name = c.fetchone()['name']
        data.append({'Position':r['position'],'Learner ID':r['learner_id'],'Name':name,'Total':r['total'],'Average':r['average']})
    df = pd.DataFrame(data)
    fname = os.path.join(os.path.dirname(__file__), f'Grade{grade_level}_{term}_{year}.xlsx')
    df.to_excel(fname,index=False)
    return send_file(fname, as_attachment=True)

# Teacher routes
@app.route('/teacher')
@login_required(role='teacher')
def teacher_dashboard():
    db = get_db(); c = db.cursor()
    teacher_id = session['user_id']
    c.execute('SELECT s.id,s.name FROM subjects s JOIN teacher_subjects ts ON s.id=ts.subject_id WHERE ts.teacher_id=?',(teacher_id,))
    subs = c.fetchall()
    return render_template('teacher_dashboard.html', subjects=subs)

@app.route('/teacher/enter/<int:subject_id>', methods=['GET','POST'])
@login_required(role='teacher')
def teacher_enter(subject_id):
    db = get_db(); c = db.cursor()
    teacher_id = session['user_id']
    c.execute('SELECT 1 FROM teacher_subjects WHERE teacher_id=? AND subject_id=?',(teacher_id,subject_id))
    if not c.fetchone():
        flash('You are not assigned this subject'); return redirect(url_for('teacher_dashboard'))
    c.execute('SELECT name FROM subjects WHERE id=?',(subject_id,))
    subject = c.fetchone()['name']
    if request.method == 'POST':
        term = request.form['term']; year = int(request.form['year'])
        for key,val in request.form.items():
            if key.startswith('score_'):
                lid = int(key.split('_',1)[1])
                if val.strip()=='': continue
                score = float(val)
                c.execute('SELECT id FROM marks WHERE learner_id=? AND subject_id=? AND term=? AND year=?',(lid,subject_id,term,year))
                ex = c.fetchone()
                if ex:
                    c.execute('UPDATE marks SET score=?, teacher_id=? WHERE id=?',(score,teacher_id,ex['id']))
                else:
                    c.execute('INSERT INTO marks (learner_id,subject_id,teacher_id,term,year,score) VALUES (?,?,?,?,?,?)',(lid,subject_id,teacher_id,term,year,score))
        db.commit(); flash('Marks saved'); return redirect(url_for('teacher_dashboard'))
    c.execute('SELECT id,name,grade FROM learners ORDER BY grade,name')
    learners = c.fetchall()
    term = request.args.get('term','Term 1'); year = int(request.args.get('year', datetime.now().year))
    c.execute('SELECT learner_id,score FROM marks WHERE subject_id=? AND term=? AND year=?',(subject_id,term,year))
    marks_map = {r['learner_id']: r['score'] for r in c.fetchall()}
    return render_template('teacher_enter.html', subject=subject, learners=learners, marks=marks_map, subject_id=subject_id, term=term, year=year)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)