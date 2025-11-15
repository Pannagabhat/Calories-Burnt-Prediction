from flask import Flask, request, jsonify, render_template
import pickle
import numpy as np
import pandas as pd 
import pickle
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from flask import session, redirect, url_for, flash

app = Flask(__name__)

# Database setup
def init_db():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )''')
    conn.commit()
    conn.close()

init_db()

with open('calories_model.pkl', 'rb') as f:
    model = pickle.load(f)


# Leaderboard route
@app.route('/leaderboard')
def leaderboard():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''SELECT u.username, COALESCE(SUM(p.prediction), 0) as total_calories
             FROM users u
             LEFT JOIN predictions p ON u.id = p.user_id
             GROUP BY u.id
             ORDER BY total_calories DESC
             LIMIT 10''')
    leaderboard = c.fetchall()
    conn.close()
    return render_template('leaderboard.html', leaderboard=leaderboard)

# Visualization data route
@app.route('/visualization_data')
def visualization_data():
    if 'user_id' not in session:
        return jsonify({'labels': [], 'values': []})
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('SELECT timestamp, prediction FROM predictions WHERE user_id = ? ORDER BY timestamp ASC', (session['user_id'],))
    rows = c.fetchall()
    conn.close()
    labels = [r[0] for r in rows]
    values = [round(r[1], 2) for r in rows]
    return jsonify({'labels': labels, 'values': values})

# Visualization page route
@app.route('/visualization')
def visualization():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('visualization.html')

# Load the model




@app.route('/')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    logged_in = True
    return render_template('index.html', logged_in=logged_in)

@app.route('/predict', methods=['POST'])
def predict():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    try:
        data = request.get_json()
        print("Received data:", data)

        # Convert and encode values
        gender = 1 if data['Gender'].lower() == 'male' else 0
        age = int(data['Age'])
        height = float(data['Height'])
        weight = float(data['Weight'])
        duration = float(data['Duration'])
        heart_rate = float(data['Heart_Rate'])
        body_temp = float(data['Body_Temp'])

        input_df = pd.DataFrame([[gender, age, height, weight, duration, heart_rate, body_temp]],
                                columns=['Gender', 'Age', 'Height', 'Weight', 'Duration', 'Heart_Rate', 'Body_Temp'])

        # Make prediction
        prediction = model.predict(input_df)[0]
        print("Prediction:", prediction)

        # Save prediction to history
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            age INTEGER,
            gender INTEGER,
            height REAL,
            weight REAL,
            duration REAL,
            heart_rate REAL,
            body_temp REAL,
            prediction REAL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )''')
        c.execute('''INSERT INTO predictions (user_id, age, gender, height, weight, duration, heart_rate, body_temp, prediction)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (session['user_id'], age, gender, height, weight, duration, heart_rate, body_temp, float(prediction)))
        conn.commit()
        conn.close()

        return jsonify({'prediction': round(float(prediction), 2)})

    except Exception as e:
        print("Error during prediction:", str(e))
        return jsonify({'error': str(e)}), 500

# Signup route
# Signup route
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        hashed_pw = generate_password_hash(password)
        try:
            conn = sqlite3.connect('users.db')
            c = conn.cursor()
            c.execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, hashed_pw))
            conn.commit()
            conn.close()
            flash('Signup successful! Please login.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already exists.')
            return redirect(url_for('signup'))
    return render_template('signup.html')

# User profile route
@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    if request.method == 'POST':
        new_username = request.form['username']
        try:
            c.execute('UPDATE users SET username = ? WHERE id = ?', (new_username, session['user_id']))
            conn.commit()
            session['username'] = new_username
            flash('Profile updated!')
        except sqlite3.IntegrityError:
            flash('Username already exists.')
    c.execute('SELECT username FROM users WHERE id = ?', (session['user_id'],))
    user = c.fetchone()
    conn.close()
    return render_template('profile.html', username=user[0])

# Password reset route
@app.route('/reset_password', methods=['GET', 'POST'])
def reset_password():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        old_pw = request.form['old_password']
        new_pw = request.form['new_password']
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT password FROM users WHERE id = ?', (session['user_id'],))
        user = c.fetchone()
        if user and check_password_hash(user[0], old_pw):
            hashed_pw = generate_password_hash(new_pw)
            c.execute('UPDATE users SET password = ? WHERE id = ?', (hashed_pw, session['user_id']))
            conn.commit()
            flash('Password updated!')
        else:
            flash('Old password incorrect.')
        conn.close()
    return render_template('reset_password.html')

# Prediction history route
@app.route('/history')
def history():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('SELECT age, gender, height, weight, duration, heart_rate, body_temp, prediction, timestamp FROM predictions WHERE user_id = ? ORDER BY timestamp DESC', (session['user_id'],))
    rows = c.fetchall()
    conn.close()
    return render_template('history.html', predictions=rows)

# Login route
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT id, password FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user[1], password):
            session['user_id'] = user[0]
            session['username'] = username
            flash('Login successful!')
            return redirect(url_for('home'))
        else:
            flash('Invalid credentials.')
            return redirect(url_for('login'))
    # If already logged in, go to prediction page
    if 'user_id' in session:
        return redirect(url_for('home'))
    return render_template('login.html')

# Logout route
@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.')
    return redirect(url_for('home'))

app.secret_key = 'your_secret_key_here'

if __name__ == '__main__':
    app.run(debug=True)
