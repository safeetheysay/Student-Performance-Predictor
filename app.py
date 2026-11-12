from flask import Flask, render_template, request, redirect, url_for, flash, session
import mysql.connector
from mysql.connector import Error
import joblib
import os

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, 'model.pkl')

import traceback
import joblib

print("--- STARTING MODEL LOAD ---")
MODEL_PATH = 'models/model.pkl'
print(f"Looking for file at: {MODEL_PATH}")

try:
    bundle = joblib.load(MODEL_PATH)
    ML_MODEL = bundle['model']
    print("✅ SUCCESS: ML Model loaded!")
except Exception as e:
    print("\n❌ CATASTROPHIC ERROR LOADING MODEL:")
    traceback.print_exc()
    ML_MODEL = None
print("--- END MODEL LOAD ---\n")
def get_db():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='',
            database='student_performance'
        )
        return conn
    except Error as e:
        print(f"Database connection error: {e}")
        return None

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute('SELECT * FROM users WHERE email = %s AND password = %s', (email, password))
        user = cursor.fetchone()
        db.close()
        
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password!', 'danger')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm = request.form.get('confirm_password')
        
        if password != confirm:
            flash('Passwords do not match!', 'danger')
            return render_template('register.html')
        
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute('SELECT * FROM users WHERE email = %s OR username = %s', (email, username))
        existing = cursor.fetchone()
        if existing:
            flash('Username or email already exists!', 'danger')
            db.close()
            return render_template('register.html')
        
        cursor.execute('INSERT INTO users (username, email, password, role) VALUES (%s, %s, %s, %s)', 
                      (username, email, password, 'teacher'))
        db.commit()
        db.close()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute('SELECT * FROM students ORDER BY id DESC')
    students = cursor.fetchall()
    db.close()
    
    return render_template('dashboard.html', students=students, username=session.get('username'))

@app.route('/add-student', methods=['GET', 'POST'])
def add_student():
    if 'user_id' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        roll = request.form.get('roll_number')
        class_name = request.form.get('class_name')
        email = request.form.get('email')
        
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute('SELECT * FROM students WHERE roll_number = %s', (roll,))
        existing = cursor.fetchone()
        if existing:
            flash('Student with this roll number already exists!', 'danger')
            db.close()
            return redirect(url_for('add_student'))
        
        cursor.execute('INSERT INTO students (name, roll_number, class_name, email) VALUES (%s, %s, %s, %s)',
                      (name, roll, class_name, email))
        db.commit()
        db.close()
        
        flash('Student added successfully!', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('add_student.html')

@app.route('/predict', methods=['GET', 'POST'])
def predict():
    if 'user_id' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))
    
    if ML_MODEL is None:
        flash('Machine Learning Model failed to load. Check the server console.', 'danger')
        return redirect(url_for('dashboard'))
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute('SELECT * FROM students ORDER BY name')
    students = cursor.fetchall()
    
    result = None
    
    if request.method == 'POST':
        student_id = request.form.get('student_id')
        attendance = float(request.form.get('attendance', 0))
        quiz = float(request.form.get('quiz', 0))
        assignment = float(request.form.get('assignment', 0))
        midterm = float(request.form.get('midterm', 0))
        
        if not all(0 <= x <= 100 for x in [attendance, quiz, assignment, midterm]):
            flash('All marks must be between 0 and 100!', 'danger')
        else:
            hours_studied = attendance / 10.0
            previous_scores = midterm
            extracurricular = 0
            sleep_hours = 7
            sample_papers = assignment / 10.0
            
            model_input = [[hours_studied, previous_scores, extracurricular, sleep_hours, sample_papers]]
            
            predicted_score = float(ML_MODEL.predict(model_input)[0])
            predicted_score = max(0.0, min(100.0, predicted_score))
            
            if predicted_score >= 85:
                grade = 'A'
            elif predicted_score >= 70:
                grade = 'B'
            elif predicted_score >= 55:
                grade = 'C'
            elif predicted_score >= 40:
                grade = 'D'
            else:
                grade = 'F'
            
            cursor.execute('''INSERT INTO marks 
                (student_id, attendance, quiz, assignment, midterm, percentage, predicted_grade) 
                VALUES (%s, %s, %s, %s, %s, %s, %s)''',
                (student_id, attendance, quiz, assignment, midterm, round(predicted_score, 2), grade))
            db.commit()
            
            cursor.execute('SELECT * FROM students WHERE id = %s', (student_id,))
            student = cursor.fetchone()
            
            result = {
                'student_name': student['name'],
                'attendance': attendance,
                'quiz': quiz,
                'assignment': assignment,
                'midterm': midterm,
                'percentage': round(predicted_score, 2),
                'grade': grade
            }
            
            flash('Prediction completed successfully.', 'success')
    
    db.close()
    return render_template('predict.html', students=students, result=result)

@app.route('/delete-user/<int:user_id>', methods=['POST'])
def delete_user(user_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('dashboard'))
    
    # Prevent admin from deleting themselves
    if user_id == session.get('user_id'):
        flash('You cannot delete your own account!', 'warning')
        return redirect(url_for('manage_users'))

    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    cursor.execute('SELECT username FROM users WHERE id = %s', (user_id,))
    user_to_delete = cursor.fetchone()
    
    if user_to_delete:
        cursor.execute('DELETE FROM users WHERE id = %s', (user_id,))
        db.commit()
        flash(f"User '{user_to_delete['username']}' has been deleted.", 'success')
    else:
        flash('User not found.', 'danger')
        
    db.close()
    return redirect(url_for('manage_users'))

@app.route('/student/<int:student_id>')
def view_student(student_id):
    if 'user_id' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute('SELECT * FROM students WHERE id = %s', (student_id,))
    student = cursor.fetchone()
    cursor.execute('SELECT * FROM marks WHERE student_id = %s ORDER BY created_at DESC', (student_id,))
    marks = cursor.fetchall()
    db.close()
    
    return render_template('view_student.html', student=student, marks=marks)

@app.route('/manage-users')
def manage_users():
    if 'user_id' not in session or session.get('role') != 'admin':
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('dashboard'))
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute('SELECT id, username, email, role FROM users ORDER BY id ASC')
    users = cursor.fetchall()
    db.close()
    
    return render_template('manage_users.html', users=users)

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)