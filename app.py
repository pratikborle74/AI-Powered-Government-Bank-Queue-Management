from flask import Flask, render_template, request, jsonify, session
from flask_cors import CORS
import sqlite3
import random
import datetime
import math
import os
from functools import wraps
import logging
import traceback

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.urandom(24)
CORS(app, supports_credentials=True)

# SQLite database setup
def init_db():
    conn = sqlite3.connect('bank_queue.db')
    c = conn.cursor()
    
    # Create tables
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  phone TEXT UNIQUE,
                  user_type TEXT,
                  created_at TIMESTAMP)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS banks
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT,
                  location TEXT,
                  current_wait_time TEXT)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS services
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  bank_id INTEGER,
                  name TEXT,
                  duration TEXT,
                  documents TEXT)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS appointments
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  bank_id INTEGER,
                  service_type TEXT,
                  appointment_time TIMESTAMP,
                  status TEXT,
                  token_number TEXT,
                  created_at TIMESTAMP)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS otps
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  phone TEXT,
                  otp TEXT,
                  expiry TIMESTAMP,
                  verified INTEGER)''')
    
    # Insert sample data if needed
    if c.execute('SELECT COUNT(*) FROM banks').fetchone()[0] == 0:
        sample_banks = [
            ('State Bank of India', 'Mumbai Central', '15 minutes'),
            ('Punjab National Bank', 'Delhi Main', '20 minutes'),
            ('Bank of Baroda', 'Chennai Central', '10 minutes'),
            ('Canara Bank', 'Bangalore Main', '40 minutes'),
            ('Union Bank of India', 'Kolkata Central', '30 minutes'),
            ('Indian Overseas Bank', 'Hyderabad Main', '12 minutes')
        ]
        c.executemany('INSERT INTO banks (name, location, current_wait_time) VALUES (?, ?, ?)', sample_banks)
        
        sample_services = [
            (1, 'Account Opening', '30 minutes', 'Aadhar Card, PAN Card, Passport Size Photo'),
            (1, 'Loan Application', '45 minutes', 'Income Proof, Aadhar Card, PAN Card, Address Proof'),
            (2, 'Account Opening', '30 minutes', 'Aadhar Card, PAN Card, Passport Size Photo'),
            (2, 'Card Services', '20 minutes', 'Aadhar Card, PAN Card'),
            (3, 'Account Opening', '30 minutes', 'Aadhar Card, PAN Card, Passport Size Photo'),
            (3, 'International Banking', '45 minutes', 'Passport, Visa, Income Proof'),
            (4, 'Account Opening', '30 minutes', 'Aadhar Card, PAN Card, Passport Size Photo'),
            (4, 'Insurance Services', '35 minutes', 'Income Proof, Identity Proof'),
            (5, 'Account Opening', '30 minutes', 'Aadhar Card, PAN Card, Passport Size Photo'),
            (5, 'Digital Banking Services', '25 minutes', 'Identity Proof, Mobile Number'),
            (6, 'Account Opening', '30 minutes', 'Aadhar Card, PAN Card, Passport Size Photo'),
            (6, 'Foreign Exchange Services', '40 minutes', 'Passport, Visa, Travel Tickets')
        ]
        c.executemany('INSERT INTO services (bank_id, name, duration, documents) VALUES (?, ?, ?, ?)', sample_services)
    
    conn.commit()
    conn.close()

# Initialize database
init_db()

def get_db_connection():
    conn = sqlite3.connect('bank_queue.db')
    conn.row_factory = sqlite3.Row
    return conn

# Simulated AI model
class AIModel:
    @staticmethod
    def predict_best_time(bank_id, service_type):
        # Simulate AI analysis
        current_hour = datetime.datetime.now().hour
        
        # Peak hours simulation (10 AM - 2 PM)
        if 10 <= current_hour < 14:
            wait_factor = random.uniform(1.5, 2.5)
        else:
            wait_factor = random.uniform(0.7, 1.2)
            
        # Generate recommendation
        hours_to_add = math.ceil(2 * wait_factor)
        best_time = datetime.datetime.now() + datetime.timedelta(hours=hours_to_add)
        
        return {
            "recommended_time": best_time.strftime("%Y-%m-%d %H:%M"),
            "estimated_wait": f"{int(60 * wait_factor)} minutes",
            "confidence": f"{random.randint(75, 95)}%"
        }

# Decorator to check if user is logged in
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({"error": "Authentication required"}), 401
        return f(*args, **kwargs)
    return decorated_function

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({"status": "healthy", "database": "SQLite"})

@app.route('/api/send-otp', methods=['POST'])
def send_otp():
    data = request.json
    phone = data.get('phone')
    
    if not phone:
        return jsonify({"error": "Phone number is required"}), 400
    
    # Generate OTP
    otp = str(random.randint(100000, 999999))
    
    # Store OTP in database with expiration (5 minutes)
    otp_expiry = datetime.datetime.now() + datetime.timedelta(minutes=5)
    
    conn = get_db_connection()
    conn.execute('INSERT OR REPLACE INTO otps (phone, otp, expiry, verified) VALUES (?, ?, ?, ?)',
                 (phone, otp, otp_expiry, 0))
    conn.commit()
    conn.close()
    
    # In a real implementation, send OTP via SMS
    logger.info(f"OTP for {phone}: {otp}")
    
    return jsonify({"message": "OTP sent successfully"})

@app.route('/api/verify-otp', methods=['POST'])
def verify_otp():
    data = request.json
    phone = data.get('phone')
    otp = data.get('otp')
    user_type = data.get('user_type', 'customer')
    
    if not phone or not otp:
        return jsonify({"error": "Phone and OTP are required"}), 400
    
    # Find the OTP record
    conn = get_db_connection()
    otp_record = conn.execute('SELECT * FROM otps WHERE phone = ?', (phone,)).fetchone()
    
    if not otp_record or otp_record['otp'] != otp:
        conn.close()
        return jsonify({"error": "Invalid OTP"}), 400
    
    # Check if OTP has expired
    if datetime.datetime.strptime(otp_record['expiry'], '%Y-%m-%d %H:%M:%S.%f') < datetime.datetime.now():
        conn.close()
        return jsonify({"error": "OTP has expired"}), 400
    
    # Check if user exists, if not create them
    user = conn.execute('SELECT * FROM users WHERE phone = ?', (phone,)).fetchone()
    if not user:
        conn.execute('INSERT INTO users (phone, user_type, created_at) VALUES (?, ?, ?)',
                     (phone, user_type, datetime.datetime.now()))
        conn.commit()
        user_id = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
    else:
        user_id = user['id']
    
    # Mark OTP as verified
    conn.execute('UPDATE otps SET verified = 1 WHERE phone = ?', (phone,))
    conn.commit()
    conn.close()
    
    # Set session
    session['user_id'] = user_id
    session['user_type'] = user_type
    
    return jsonify({
        "message": "OTP verified successfully",
        "user_id": user_id,
        "user_type": user_type
    })

@app.route('/api/banks', methods=['GET'])
def get_banks():
    conn = get_db_connection()
    banks = conn.execute('SELECT * FROM banks').fetchall()
    conn.close()
    
    banks_list = [dict(bank) for bank in banks]
    return jsonify(banks_list)

@app.route('/api/services/<bank_id>', methods=['GET'])
def get_services(bank_id):
    conn = get_db_connection()
    services = conn.execute('SELECT * FROM services WHERE bank_id = ?', (bank_id,)).fetchall()
    conn.close()
    
    services_list = []
    for service in services:
        service_dict = dict(service)
        # Convert documents string to list
        service_dict['documents'] = service_dict['documents'].split(', ')
        services_list.append(service_dict)
    
    return jsonify(services_list)

@app.route('/api/ai-recommendation', methods=['POST'])
@login_required
def get_ai_recommendation():
    data = request.json
    bank_id = data.get('bank_id')
    service_type = data.get('service_type')
    
    if not bank_id or not service_type:
        return jsonify({"error": "Bank ID and service type are required"}), 400
    
    # Get AI recommendation
    ai_model = AIModel()
    recommendation = ai_model.predict_best_time(bank_id, service_type)
    
    return jsonify(recommendation)

@app.route('/api/book-appointment', methods=['POST'])
@login_required
def book_appointment():
    try:
        data = request.json
        bank_id = data.get('bank_id')
        service_type = data.get('service_type')
        appointment_time = data.get('appointment_time')
        
        if not all([bank_id, service_type, appointment_time]):
            return jsonify({"error": "Bank ID, service type, and appointment time are required"}), 400
        
        # Generate token number
        token_number = generate_token_number(bank_id)
        
        # Parse appointment time - handle both formats
        try:
            # Try parsing with seconds first
            appointment_datetime = datetime.datetime.strptime(appointment_time, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                # Try parsing without seconds
                appointment_datetime = datetime.datetime.strptime(appointment_time, "%Y-%m-%d %H:%M")
            except ValueError:
                return jsonify({"error": "Invalid date format. Use YYYY-MM-DD HH:MM or YYYY-MM-DD HH:MM:SS"}), 400
        
        # Create appointment
        conn = get_db_connection()
        conn.execute('''INSERT INTO appointments 
                        (user_id, bank_id, service_type, appointment_time, status, token_number, created_at) 
                        VALUES (?, ?, ?, ?, ?, ?, ?)''',
                     (session['user_id'], bank_id, service_type, appointment_datetime, "scheduled", token_number, datetime.datetime.now()))
        conn.commit()
        appointment_id = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.close()
        
        return jsonify({
            "message": "Appointment booked successfully",
            "appointment_id": appointment_id,
            "token_number": token_number
        })
    
    except Exception as e:
        logger.error(f"Error booking appointment: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({"error": "Failed to book appointment. Please try again."}), 500

@app.route('/api/user-appointments', methods=['GET'])
@login_required
def get_user_appointments():
    user_id = session['user_id']
    conn = get_db_connection()
    appointments = conn.execute('SELECT * FROM appointments WHERE user_id = ? ORDER BY appointment_time DESC', (user_id,)).fetchall()
    conn.close()
    
    appointments_list = []
    for appointment in appointments:
        appointment_dict = dict(appointment)
        
        # Get bank name
        conn = get_db_connection()
        bank = conn.execute('SELECT name FROM banks WHERE id = ?', (appointment_dict['bank_id'],)).fetchone()
        conn.close()
        
        appointment_dict['bank_name'] = bank['name'] if bank else "Unknown"
        appointments_list.append(appointment_dict)
    
    return jsonify(appointments_list)

@app.route('/api/admin/dashboard', methods=['GET'])
@login_required
def admin_dashboard():
    if session.get('user_type') != 'admin':
        return jsonify({"error": "Admin access required"}), 403
    
    conn = get_db_connection()
    
    # Get stats for admin dashboard
    total_appointments = conn.execute('SELECT COUNT(*) FROM appointments').fetchone()[0]
    
    today_start = datetime.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + datetime.timedelta(days=1)
    
    today_appointments = conn.execute('SELECT COUNT(*) FROM appointments WHERE appointment_time BETWEEN ? AND ?',
                                     (today_start, today_end)).fetchone()[0]
    
    # Get bank-wise stats
    banks = conn.execute('SELECT * FROM banks').fetchall()
    bank_stats = []
    for bank in banks:
        bank_appointments = conn.execute('''SELECT COUNT(*) FROM appointments 
                                          WHERE bank_id = ? AND appointment_time BETWEEN ? AND ?''',
                                       (bank['id'], today_start, today_end)).fetchone()[0]
        bank_stats.append({
            "bank_name": bank['name'],
            "appointments_today": bank_appointments,
            "current_wait_time": bank['current_wait_time']
        })
    
    conn.close()
    
    return jsonify({
        "total_appointments": total_appointments,
        "today_appointments": today_appointments,
        "bank_stats": bank_stats
    })

@app.route('/api/bank-id/<bank_name>', methods=['GET'])
def get_bank_id(bank_name):
    conn = get_db_connection()
    bank = conn.execute('SELECT id FROM banks WHERE name = ?', (bank_name,)).fetchone()
    conn.close()
    
    if bank:
        return jsonify({"bank_id": bank['id']})
    else:
        return jsonify({"error": "Bank not found"}), 404

@app.route('/api/health/db', methods=['GET'])
def health_db():
    try:
        conn = get_db_connection()
        conn.execute('SELECT 1')
        conn.close()
        return jsonify({"status": "healthy", "database": "connected"})
    except Exception as e:
        return jsonify({"status": "unhealthy", "database": "disconnected", "error": str(e)}), 500

def generate_token_number(bank_id):
    # Generate a unique token number for the appointment
    today_start = datetime.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + datetime.timedelta(days=1)
    
    conn = get_db_connection()
    todays_appointments = conn.execute('''SELECT COUNT(*) FROM appointments 
                                        WHERE bank_id = ? AND appointment_time BETWEEN ? AND ?''',
                                     (bank_id, today_start, today_end)).fetchone()[0]
    conn.close()
    
    return f"T{todays_appointments + 1:03d}"

if __name__ == '__main__':
    # Create templates directory if it doesn't exist
    if not os.path.exists('templates'):
        os.makedirs('templates')
    
    # Save the HTML as a template
    with open('templates/index.html', 'w', encoding='utf-8') as f:
        f.write('''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI-Powered Government Bank Queue Management</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        :root {
            --primary: #0d6efd;
            --secondary: #6c757d;
            --success: #198754;
            --info: #0dcaf0;
            --warning: #ffc107;
            --danger: #dc3545;
            --light: #f8f9fa;
            --dark: #212529;
            --ibm-blue: #0062ff;
            --ibm-purple: #8a3ffc;
            --gold: #FFD700;
        }
       
        body {
            background-color: #f5f7f9;
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        }
       
        .card {
            border-radius: 10px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
            transition: transform 0.3s;
            margin-bottom: 20px;
            border: none;
        }
       
        .card:hover {
            transform: translateY(-5px);
        }
       
        .service-card {
            cursor: pointer;
            height: 100%;
            border-left: 4px solid var(--ibm-blue);
        }
       
        .service-card.selected {
            border-left: 4px solid var(--success);
            background-color: #f0f9ff;
        }
       
        .navbar-brand {
            font-weight: 700;
        }
       
        .section {
            display: none;
        }
       
        .active-section {
            display: block;
            animation: fadeIn 0.5s;
        }
       
        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }
       
        .step-progress {
            display: flex;
            justify-content: space-between;
            margin-bottom: 2rem;
            position: relative;
        }
       
        .step-progress::before {
            content: '';
            position: absolute;
            top: 15px;
            left: 0;
            right: 0;
            height: 4px;
            background-color: #e9ecef;
            z-index: 1;
        }
       
        .progress-bar {
            position: absolute;
            top: 15px;
            left: 0;
            height: 4px;
            background-color: var(--ibm-blue);
            z-index: 2;
            transition: width 0.3s ease;
        }
       
        .step {
            width: 34px;
            height: 34px;
            background-color: #e9ecef;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 600;
            position: relative;
            z-index: 3;
        }
       
        .step.active {
            background-color: var(--ibm-blue);
            color: white;
        }
       
        .step.completed {
            background-color: var(--success);
            color: white;
        }
       
        .step-label {
            position: absolute;
            top: 100%;
            left: 50%;
            transform: translateX(-50%);
            margin-top: 8px;
            white-space: nowrap;
            font-size: 0.875rem;
            color: var(--secondary);
        }
       
        .step.active .step-label {
            color: var(--ibm-blue);
            font-weight: 600;
        }
       
        .booking-card {
            border-left: 4px solid var(--ibm-blue);
        }
       
        .document-list {
            list-style-type: none;
            padding-left: 0;
        }
       
        .document-list li {
            padding: 0.5rem 0;
            border-bottom: 1px solid #eee;
        }
       
        .document-list li:last-child {
            border-bottom: none;
        }
       
        .document-list li::before {
            content: "•";
            color: var(--ibm-blue);
            font-weight: bold;
            display: inline-block;
            width: 1em;
            margin-left: -1em;
        }
       
        .slot-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
            gap: 10px;
        }
       
        .slot-btn {
            padding: 10px;
            text-align: center;
            border: 1px solid #dee2e6;
            border-radius: 5px;
            background-color: white;
            cursor: pointer;
            transition: all 0.2s;
        }
       
        .slot-btn:hover {
            background-color: #e9ecef;
        }
       
        .slot-btn.selected {
            background-color: var(--ibm-blue);
            color: white;
            border-color: var(--ibm-blue);
        }
       
        .slot-btn.disabled {
            background-color: #f8f9fa;
            color: #6c757d;
            cursor: not-allowed;
        }
       
        .ai-recommendation {
            background-color: #e6f1ff;
            border-left: 4px solid var(--ibm-purple);
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
        }
       
        .service-badge {
            position: absolute;
            top: 10px;
            right: 10px;
        }
       
        .nav-link {
            color: rgba(255, 255, 255, 0.8);
        }
       
        .nav-link:hover {
            color: white;
        }
       
        .ibm-header {
            background: linear-gradient(135deg, var(--ibm-blue), var(--ibm-purple));
            color: white;
            padding: 30px 0;
            margin-bottom: 30px;
        }
       
        .assistant-chat {
            position: fixed;
            bottom: 20px;
            right: 20px;
            width: 60px;
            height: 60px;
            background-color: var(--ibm-blue);
            color: white;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
            z-index: 1000;
        }
       
        .ai-prediction {
            background-color: #f8f9fa;
            border-radius: 8px;
            padding: 15px;
            margin-top: 15px;
            border-left: 4px solid var(--ibm-purple);
        }
       
        .date-btn {
            padding: 8px 12px;
            margin: 5px;
            border: 1px solid #ddd;
            border-radius: 5px;
            background: white;
            cursor: pointer;
            transition: all 0.2s;
        }
       
        .date-btn:hover {
            background: #f0f0f0;
        }
       
        .date-btn.selected {
            background: var(--ibm-blue);
            color: white;
            border-color: var(--ibm-blue);
        }
       
        .calendar {
            display: grid;
            grid-template-columns: repeat(7, 1fr);
            gap: 5px;
        }
       
        .calendar-day {
            padding: 10px;
            text-align: center;
            border-radius: 5px;
            cursor: pointer;
        }
       
        .calendar-day:hover {
            background: #f0f0f0;
        }
       
        .calendar-day.selected {
            background: var(--ibm-blue);
            color: white;
        }
       
        .calendar-day.disabled {
            color: #ccc;
            cursor: not-allowed;
        }
       
        /* New styles for authentication */
        .auth-container {
            max-width: 500px;
            margin: 0 auto;
            padding: 30px;
            background: white;
            border-radius: 10px;
            box-shadow: 0 0 20px rgba(0,0,0,0.1);
        }
       
        .auth-tabs {
            display: flex;
            margin-bottom: 20px;
            border-bottom: 1px solid #dee2e6;
        }
       
        .auth-tab {
            padding: 10px 20px;
            cursor: pointer;
            border-bottom: 3px solid transparent;
        }
       
        .auth-tab.active {
            border-bottom: 3px solid var(--ibm-blue);
            color: var(--ibm-blue);
            font-weight: 600;
        }
       
        .bank-logo {
            height: 60px;
            width: 60px;
            border-radius: 50%;
            background: var(--ibm-blue);
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
            margin-right: 15px;
        }
       
        .confetti {
            position: absolute;
            width: 10px;
            height: 10px;
            background-color: var(--ibm-blue);
            opacity: 0.7;
        }
       
        .gold-badge {
            background: linear-gradient(135deg, var(--gold), #FFA500);
            color: white;
        }
       
        .user-type-card {
            cursor: pointer;
            transition: all 0.3s;
            height: 100%;
        }
       
        .user-type-card:hover {
            transform: translateY(-5px);
        }
       
        .user-type-card.selected {
            border: 2px solid var(--ibm-blue);
            background-color: #f0f9ff;
        }
       
        .logout-btn {
            position: fixed;
            top: 20px;
            right: 20px;
            z-index: 1000;
        }
       
        .nav-buttons {
            display: flex;
            justify-content: space-between;
            margin-top: 30px;
        }
       
        .otp-input {
            letter-spacing: 30px;
            font-size: 24px;
            font-weight: bold;
            padding: 10px;
            text-align: center;
            border: 2px solid #ddd;
            border-radius: 8px;
            width: 100%;
        }
       
        .otp-input:focus {
            outline: none;
            border-color: var(--ibm-blue);
        }
       
        .countdown {
            font-size: 18px;
            font-weight: bold;
            color: var(--ibm-blue);
        }
       
        .admin-dashboard {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
        }
       
        .stat-card {
            border-left: 4px solid var(--ibm-blue);
        }
    </style>
</head>
<body>
    <!-- Logout Button (initially hidden) -->
    <button class="btn btn-outline-danger logout-btn d-none" id="logout-btn">
        <i class="fas fa-sign-out-alt me-1"></i> Logout
    </button>

    <!-- IBM Header -->
    <div class="ibm-header">
        <div class="container">
            <div class="row align-items-center">
                <div class="col-md-8">
                    <h1><i class="fas fa-brain me-2"></i>AI-Powered Government Bank Queue Management</h1>
                    <p class="lead">Powered by IBM Granite AI Models & MongoDB Integration</p>
                </div>
                <div class="col-md-4 text-md-end">
                    <img src="https://upload.wikimedia.org/wikipedia/commons/thumb/5/51/IBM_logo.svg/800px-IBM_logo.svg.png" height="40" alt="IBM Logo">
                </div>
            </div>
        </div>
    </div>

    <div class="container">
        <!-- User Type Selection Section -->
        <section id="user-type-section" class="section active-section">
            <h2 class="text-center mb-4">Select Your Role</h2>
            <p class="text-center text-muted mb-5">Are you a user looking for banking services or an administrator?</p>
           
            <div class="row">
                <div class="col-md-6 mb-4">
                    <div class="card user-type-card" data-user-type="user">
                        <div class="card-body text-center p-5">
                            <i class="fas fa-user fa-4x text-primary mb-3"></i>
                            <h3 class="card-title">User</h3>
                            <p class="card-text">Access banking services, book appointments, and manage your queue tokens</p>
                        </div>
                    </div>
                </div>
                <div class="col-md-6 mb-4">
                    <div class="card user-type-card" data-user-type="admin">
                        <div class="card-body text-center p-5">
                            <i class="fas fa-lock fa-4x text-primary mb-3"></i>
                            <h3 class="card-title">Administrator</h3>
                            <p class="card-text">Manage queue system, view analytics, and configure bank services</p>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <!-- OTP Authentication Section -->
        <section id="otp-section" class="section">
            <div class="auth-container">
                <h3 class="text-center mb-4">Mobile Verification</h3>
                <p class="text-center text-muted mb-4">We've sent a 6-digit OTP to your mobile number</p>
                
                <div class="mb-4">
                    <label for="otp-input" class="form-label">Enter OTP</label>
                    <input type="text" class="form-control otp-input" id="otp-input" maxlength="6" placeholder="______">
                </div>
                
                <div class="d-flex justify-content-between align-items-center mb-4">
                    <div id="countdown" class="countdown">02:00</div>
                    <button class="btn btn-link p-0" id="resend-otp" disabled>Resend OTP</button>
                </div>
                
                <button class="btn btn-primary w-100 mb-3" id="verify-otp">Verify & Continue</button>
                
                <div class="text-center mt-3">
                    <button class="btn btn-outline-secondary" id="back-to-auth">
                        <i class="fas fa-arrow-left me-1"></i> Back
                    </button>
                </div>
            </div>
        </section>

        <!-- Authentication Section -->
        <section id="auth-section" class="section">
            <div class="auth-container">
                <div class="auth-tabs">
                    <div class="auth-tab active" id="login-tab">Login</div>
                    <div class="auth-tab" id="register-tab">Register</div>
                </div>
               
                <!-- Login Form -->
                <div id="login-form">
                    <h3 class="text-center mb-4">Welcome Back</h3>
                    <div class="mb-3">
                        <label for="login-phone" class="form-label">Mobile Number</label>
                        <div class="input-group">
                            <span class="input-group-text">+91</span>
                            <input type="tel" class="form-control" id="login-phone" placeholder="Enter your mobile number" maxlength="10">
                        </div>
                    </div>
                    <button class="btn btn-primary w-100 mb-3" id="send-otp-login">Send OTP</button>
                    <div class="text-center mt-3">
                        <button class="btn btn-outline-secondary" id="back-to-user-type">
                            <i class="fas fa-arrow-left me-1"></i> Back
                        </button>
                    </div>
                </div>
               
                <!-- Register Form -->
                <div id="register-form" class="d-none">
                    <h3 class="text-center mb-4">Create Account</h3>
                    <div class="row">
                        <div class="col-md-6 mb-3">
                            <label for="register-fname" class="form-label">First Name</label>
                            <input type="text" class="form-control" id="register-fname" placeholder="First name">
                        </div>
                        <div class="col-md-6 mb-3">
                            <label for="register-lname" class="form-label">Last Name</label>
                            <input type="text" class="form-control" id="register-lname" placeholder="Last name">
                        </div>
                    </div>
                    <div class="mb-3">
                        <label for="register-email" class="form-label">Email Address</label>
                        <input type="email" class="form-control" id="register-email" placeholder="Enter your email">
                    </div>
                    <div class="mb-3">
                        <label for 'register-phone' class="form-label">Mobile Number</label>
                        <div class="input-group">
                            <span class="input-group-text">+91</span>
                            <input type="tel" class="form-control" id="register-phone" placeholder="Enter your mobile number" maxlength="10">
                        </div>
                    </div>
                    <button class="btn btn-primary w-100" id="send-otp-register">Send OTP</button>
                    <div class="text-center mt-3">
                        <button class="btn btn-outline-secondary" id="back-to-user-type-register">
                            <i class="fas fa-arrow-left me-1"></i> Back
                        </button>
                    </div>
                </div>
            </div>
        </section>

        <!-- Admin Dashboard Section -->
        <section id="admin-section" class="section">
            <div class="row justify-content-center">
                <div class="col-lg-10">
                    <div class="card">
                        <div class="card-body p-4">
                            <h2 class="text-center mb-4">Admin Dashboard</h2>
                           
                            <div class="admin-dashboard mb-5">
                                <div class="card stat-card">
                                    <div class="card-body">
                                        <div class="d-flex align-items-center">
                                            <div class="bg-primary p-3 rounded me-3">
                                                <i class="fas fa-users fa-2x text-white"></i>
                                            </div>
                                        <div>
                                            <h5 class="card-title mb-0">Total Users</h5>
                                            <p class="card-text display-6">1,248</p>
                                        </div>
                                        </div>
                                    </div>
                                </div>
                               
                                <div class="card stat-card">
                                    <div class="card-body">
                                        <div class="d-flex align-items-center">
                                            <div class="bg-success p-3 rounded me-3">
                                                <i class="fas fa-calendar-check fa-2x text-white"></i>
                                            </div>
                                        <div>
                                            <h5 class="card-title mb-0">Today's Appointments</h5>
                                            <p class="card-text display-6">86</p>
                                        </div>
                                        </div>
                                    </div>
                                </div>
                               
                                <div class="card stat-card">
                                    <div class="card-body">
                                        <div class="d-flex align-items-center">
                                            <div class="bg-info p-3 rounded me-3">
                                                <i class="fas fa-clock fa-2x text-white"></i>
                                            </div>
                                        <div>
                                            <h5 class="card-title mb-0">Avg. Wait Time</h5>
                                            <p class="card-text display-6">18 min</p>
                                        </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                           
                            <div class="row">
                                <div class="col-md-4 mb-4">
                                    <div class="card service-card">
                                        <div class="card-body text-center p-4">
                                            <i class="fas fa-chart-line fa-3x text-primary mb-3"></i>
                                            <h3 class="card-title">Queue Analytics</h3>
                                            <p class="card-text">View real-time queue statistics and performance metrics</p>
                                        </div>
                                    </div>
                                </div>
                                <div class="col-md-4 mb-4">
                                    <div class="card service-card">
                                        <div class="card-body text-center p-4">
                                            <i class="fas fa-cog fa-3x text-primary mb-3"></i>
                                            <h3 class="card-title">Service Management</h3>
                                            <p class="card-text">Configure banking services and appointment settings</p>
                                        </div>
                                    </div>
                                </div>
                                <div class="col-md-4 mb-4">
                                    <div class="card service-card">
                                        <div class="card-body text-center p-4">
                                            <i class="fas fa-users fa-3x text-primary mb-3"></i>
                                            <h3 class="card-title">User Management</h3>
                                            <p class="card-text">Manage user accounts and access permissions</p>
                                        </div>
                                    </div>
                                </div>
                            </div>
                           
                            <div class="nav-buttons">
                                <button class="btn btn-outline-secondary" id="admin-back-button">
                                    <i class="fas fa-arrow-left me-1"></i> Back
                                </button>
                                <button class="btn btn-primary" id="admin-view-reports">
                                    View Reports <i class="fas fa-arrow-right ms-1"></i>
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <!-- AI Recommendation Banner -->
        <div class="ai-recommendation d-none" id="ai-banner">
            <div class="d-flex">
                <div class="me-3">
                    <i class="fas fa-robot fa-2x text-purple"></i>
                </div>
                <div>
                    <h4><i class="fas fa-lightbulb me-2"></i>AI Recommendation</h4>
                    <p class="mb-0" id="ai-recommendation-text">Based on your profile and current wait times, I recommend starting with the State Bank which has the shortest queue right now.</p>
                </div>
            </div>
        </div>

        <!-- Banks Section -->
        <section id="banks-section" class="section">
            <h2 class="text-center mb-4">Select a Government Bank</h2>
            <p class="text-center text-muted mb-5">Choose from available government banks or let our AI assistant recommend the best option for you</p>
           
            <div class="row">
                <div class="col-md-4 mb-4">
                    <div class="card service-card" data-bank="sbi">
                        <div class="card-body p-4">
                            <span class="service-badge badge bg-success"><i class="fas fa-clock me-1"></i> 15 min wait</span>
                            <div class="d-flex align-items-center mb-3">
                                <div class="bank-logo">SBI</div>
                                <h3 class="card-title mb-0">State Bank of India</h3>
                            </div>
                            <p class="card-text">India's largest bank with over 22,000 branches nationwide</p>
                            <div class="ai-prediction">
                                <small><i class="fas fa-robot me-1"></i> AI Prediction: Medium demand today</small>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-4 mb-4">
                    <div class="card service-card" data-bank="pnb">
                        <div class="card-body p-4">
                            <span class="service-badge badge bg-warning"><i class="fas fa-clock me-1"></i> 25 min wait</span>
                            <div class="d-flex align-items-center mb-3">
                                <div class="bank-logo" style="background-color: #8a3ffc;">PNB</div>
                                <h3 class="card-title mb-0">Punjab National Bank</h3>
                            </div>
                            <p class="card-text">One of India's oldest banks with strong nationwide presence</p>
                            <div class="ai-prediction">
                                <small><i class="fas fa-robot me-1"></i> AI Prediction: Low demand today</small>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-4 mb-4">
                    <div class="card service-card" data-bank="bob">
                        <div class="card-body p-4">
                            <span class="service-badge badge bg-success"><i class="fas fa-clock me-1"></i> 10 min wait</span>
                            <div class="d-flex align-items-center mb-3">
                                <div class="bank-logo" style="background-color: #198754;">BOB</div>
                                <h3 class="card-title mb-0">Bank of Baroda</h3>
                            </div>
                            <p class="card-text">International banking services with strong domestic network</p>
                            <div class="ai-prediction">
                                <small><i class="fas fa-robot me-1"></i> AI Prediction: High demand - book soon</small>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
           
            <div class="row">
                <div class="col-md-4 mb-4">
                    <div class="card service-card" data-bank="canara">
                        <div class="card-body p-4">
                            <span class="service-badge badge bg-danger"><i class="fas fa-clock me-1"></i> 40 min wait</span>
                            <div class="d-flex align-items-center mb-3">
                                <div class="bank-logo" style="background-color: #dc3545;">CB</div>
                                <h3 class="card-title mb-0">Canara Bank</h3>
                            </div>
                            <p class="card-text">Premier public sector bank with excellent customer service</p>
                            <div class="ai-prediction">
                                <small><i class="fas fa-robot me-1"></i> AI Prediction: Peak hours now, try later</small>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-4 mb-4">
                    <div class="card service-card" data-bank="union">
                        <div class="card-body p-4">
                            <span class="service-badge badge bg-warning"><i class="fas fa-clock me-1"></i> 30 min wait</span>
                            <div class="d-flex align-items-center mb-3">
                                <div class="bank-logo" style="background-color: #ffc107; color: #212529;">UBI</div>
                                <h3 class="card-title mb-0">Union Bank of India</h3>
                            </div>
                            <p class="card-text">Government-owned bank with innovative digital solutions</p>
                            <div class="ai-prediction">
                                <small><i class="fas fa-robot me-1"></i> AI Prediction: Better tomorrow morning</small>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-4 mb-4">
                    <div class="card service-card" data-bank="indian">
                        <div class="card-body p-4">
                            <span class="service-badge badge bg-success"><i class="fas fa-clock me-1"></i> 12 min wait</span>
                            <div class="d-flex align-items-center mb-3">
                                <div class="bank-logo" style="background-color: #0dcaf0; color: #212529;">IOB</div>
                                <h3 class="card-title mb-0">Indian Overseas Bank</h3>
                            </div>
                            <p class="card-text">Specialized in foreign exchange services and NRI banking</p>
                            <div class="ai-prediction">
                                <small><i class="fas fa-robot me-1"></i> AI Prediction: Low wait times today</small>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
           
            <div class="nav-buttons">
                <button class="btn btn-outline-secondary" id="banks-back-button">
                    <i class="fas fa-arrow-left me-1"></i> Back
                </button>
            </div>
        </section>

        <!-- Service Workflow Section -->
        <section id="workflow-section" class="section">
            <div class="row justify-content-center">
                <div class="col-lg-10">
                    <div class="card">
                        <div class="card-body p-4">
                            <!-- Progress Steps -->
                            <div class="step-progress mb-5">
                                <div class="progress-bar" style="width: 0%;"></div>
                                <div class="step active" id="step-1">
                                    <span>1</span>
                                    <span class="step-label">Bank</span>
                                </div>
                                <div class="step" id="step-2">
                                    <span>2</span>
                                    <span class="step-label">Service</span>
                                </div>
                                <div class="step" id="step-3">
                                    <span>3</span>
                                    <span class="step-label">Documents</span>
                                </div>
                                <div class="step" id="step-4">
                                    <span>4</span>
                                    <span class="step-label">Booking</span>
                                </div>
                                <div class="step" id="step-5">
                                    <span>5</span>
                                    <span class="step-label">Confirm</span>
                                </div>
                            </div>

                            <!-- Step 1: Bank Selection -->
                            <div class="step-content" id="step-content-1">
                                <h3 class="mb-4">Select Bank</h3>
                                <div id="bank-options" class="row">
                                    <!-- Dynamically generated based on bank -->
                                </div>
                                <div class="nav-buttons">
                                    <button class="btn btn-outline-secondary" id="workflow-back-button">
                                        <i class="fas fa-arrow-left me-1"></i> Back
                                    </button>
                                    <button class="btn btn-primary next-step" data-next="2">Next <i class="fas fa-arrow-right ms-1"></i></button>
                                </div>
                            </div>

                            <!-- Step 2: Service Selection -->
                            <div class="step-content d-none" id="step-content-2">
                                <h3 class="mb-4">Select Banking Service</h3>
                                <div id="service-options" class="row">
                                    <!-- Dynamically generated based on service -->
                                </div>
                                <div class="nav-buttons">
                                    <button class="btn btn-outline-secondary prev-step" data-prev="1">
                                        <i class="fas fa-arrow-left me-1"></i> Previous
                                    </button>
                                    <button class="btn btn-primary next-step" data-next="3">Next <i class="fas fa-arrow-right ms-1"></i></button>
                                </div>
                            </div>

                            <!-- Step 3: Required Documents -->
                            <div class="step-content d-none" id="step-content-3">
                                <h3 class="mb-4">Required Documents</h3>
                                <p>Please bring the following documents for your appointment:</p>
                                <ul class="document-list" id="documents-list">
                                    <!-- Dynamically generated -->
                                </ul>
                                <div class="form-check mb-4">
                                    <input class="form-check-input" type="checkbox" id="documents-check">
                                    <label class="form-check-label" for="documents-check">
                                        I confirm I have all the required documents
                                    </label>
                                </div>
                                <div class="nav-buttons">
                                    <button class="btn btn-outline-secondary prev-step" data-prev="2">
                                        <i class="fas fa-arrow-left me-1"></i> Previous
                                    </button>
                                    <button class="btn btn-primary next-step" data-next="4">Next <i class="fas fa-arrow-right ms-1"></i></button>
                                </div>
                            </div>

                            <!-- Step 4: Slot Booking -->
                            <div class="step-content d-none" id="step-content-4">
                                <h3 class="mb-4">Select Time Slot</h3>
                                <div class="row">
                                    <div class="col-md-5 mb-4">
                                        <div class="card">
                                            <div class="card-body">
                                                <h5 class="card-title">Select Date</h5>
                                                <div id="date-selection">
                                                    <div class="d-flex flex-wrap mb-3" id="date-buttons">
                                                        <!-- Date buttons will be added here -->
                                                    </div>
                                                    <div id="datepicker" class="calendar">
                                                        <!-- Calendar will be generated here -->
                                                    </div>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                    <div class="col-md-7">
                                        <div class="card">
                                            <div class="card-body">
                                                <h5 class="card-title">Available Time Slots</h5>
                                                <p id="selected-date" class="text-muted">Please select a date first</p>
                                                <div class="slot-grid" id="time-slots">
                                                    <!-- Time slots will be generated here -->
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                                <div class="nav-buttons">
                                    <button class="btn btn-outline-secondary prev-step" data-prev="3">
                                        <i class="fas fa-arrow-left me-1"></i> Previous
                                    </button>
                                    <button class="btn btn-primary next-step" data-next="5">Next <i class="fas fa-arrow-right ms-1"></i></button>
                                </div>
                            </div>

                            <!-- Step 5: Confirmation -->
                            <div class="step-content d-none" id="step-content-5">
                                <h3 class="mb-4">Confirm Your Booking</h3>
                                <div class="card booking-card">
                                    <div class="card-body">
                                        <h5 class="card-title">Booking Summary</h5>
                                        <div class="row">
                                            <div class="col-md-6">
                                                <p><strong>Bank:</strong> <span id="confirm-bank">State Bank of India</span></p>
                                                <p><strong>Service:</strong> <span id="confirm-service">New Account Opening</span></p>
                                                <p><strong>Branch:</strong> <span id="confirm-branch">Main Branch</span></p>
                                            </div>
                                            <div class="col-md-6">
                                                <p><strong>Date:</strong> <span id="confirm-date">15 Oct, 2023</span></p>
                                                <p><strong>Time:</strong> <span id="confirm-time">10:00 AM</span></p>
                                                <p><strong>Token No:</strong> <span id="confirm-token">B1032</span></p>
                                            </div>
                                        </div>
                                        <div class="mt-3">
                                            <p class="mb-1"><strong>Required Documents:</strong></p>
                                            <ul class="document-list" id="confirm-documents">
                                                <!-- Dynamically generated -->
                                            </ul>
                                        </div>
                                    </div>
                                </div>
                                <div class="alert alert-info mt-4">
                                    <i class="fas fa-info-circle me-2"></i>
                                    You will receive a confirmation message and a reminder 1 hour before your appointment.
                                </div>
                                <div class="nav-buttons">
                                    <button class="btn btn-outline-secondary prev-step" data-prev="4">
                                        <i class="fas fa-arrow-left me-1"></i> Previous
                                    </button>
                                    <button class="btn btn-success" id="confirm-booking">Confirm Booking</button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <!-- Booking Success Section -->
        <section id="success-section" class="section">
            <div class="row justify-content-center">
                <div class="col-md-8 col-lg-6">
                    <div class="card">
                        <div class="card-body text-center p-5 position-relative">
                            <div class="text-success mb-4">
                                <i class="fas fa-check-circle fa-5x"></i>
                            </div>
                            <h2 class="card-title mb-3">Booking Confirmed!</h2>
                            <p class="card-text">Your appointment has been successfully booked.</p>
                            <div class="alert alert-info text-start">
                                <p class="mb-1"><strong>Token Number:</strong> <span id="success-token">B1032</span></p>
                                <p class="mb-1"><strong>Date & Time:</strong> <span id="success-datetime">15 October, 2023 at 10:00 AM</span></p>
                                <p class="mb-0"><strong>Bank Branch:</strong> <span id="success-bank">State Bank of India, Main Branch</span></p>
                            </div>
                            <p>You will receive a confirmation message shortly and a reminder 1 hour before your appointment.</p>
                            <div class="mt-4">
                                <button class="btn btn-primary me-2" id="new-booking">Book Another Service</button>
                                <button class="btn btn-outline-secondary" id="view-bookings">View My Bookings</button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </section>
    </div>

    <!-- AI Assistant Button -->
    <div class="assistant-chat">
        <i class="fas fa-robot fa-2x"></i>
    </div>

    <footer class="bg-dark text-white py-4 mt-5">
        <div class="container">
            <div class="row">
                <div class="col-md-6">
                    <h5>AI-Powered Government Bank Queue Management</h5>
                    <p>Leveraging IBM Granite AI models for efficient banking service delivery</p>
                </div>
                <div class="col-md-6 text-md-end">
                    <img src="https://upload.wikimedia.org/wikipedia/commons/thumb/5/51/IBM_logo.svg/800px-IBM_logo.svg.png" height="30" alt="IBM Logo">
                    <p class="mt-2">Powered by IBM Watsonx & MongoDB</p>
                </div>
            </div>
            <div class="text-center mt-3">
                <p class="mb-0">© 2023 Smart Bank Queue Management System | Built with IBM AI Technology</p>
            </div>
        </div>
    </footer>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <script>
    document.addEventListener('DOMContentLoaded', function() {
        // API base URL
        const API_BASE = '/api';
        
        // Service definitions with options and requirements
        const banks = {
            'sbi': {
                name: 'State Bank of India',
                services: [
                    { id: 'new-account', name: 'New Account Opening', icon: 'plus-circle' },
                    { id: 'credit-card', name: 'Credit Card Application', icon: 'credit-card' },
                    { id: 'loan', name: 'Loan Application', icon: 'file-invoice-dollar' },
                    { id: 'update-account', name: 'Account Update', icon: 'user-edit' },
                    { id: 'passbook', name: 'Passbook Update', icon: 'book' },
                    { id: 'atm-card', name: 'ATM Card Request', icon: 'money-check' }
                ],
                documents: {
                    'new-account': [
                        'Proof of Identity (Aadhaar, PAN, Voter ID, or Driving License)',
                        'Proof of Address (Aadhaar, Utility Bill, or Rental Agreement)',
                        'Passport-sized Photographs (2 copies)',
                        'PAN Card',
                        'Initial Deposit amount (varies by account type)'
                    ],
                    'credit-card': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof (Salary slips/ITR)',
                        'Bank Statements (last 3 months)',
                        'Passport-sized Photograph'
                    ],
                    'loan': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements (last 6 months)',
                        'Property Documents (for home loan)',
                        'Business Proof (for business loan)'
                    ],
                    'update-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Existing Account Details',
                        'Update Request Form'
                    ],
                    'passbook': [
                        'Existing Passbook',
                        'Account Number',
                        'Identity Proof'
                    ],
                    'atm-card': [
                        'Proof of Identity',
                        'Account Number',
                        'Passport-sized Photograph'
                    ]
                },
                branches: ['Main Branch', 'City Branch', 'West Branch', 'East Branch']
            },
            'pnb': {
                name: 'Punjab National Bank',
                services: [
                    { id: 'new-account', name: 'New Account Opening', icon: 'plus-circle' },
                    { id: 'credit-card', name: 'Credit Card Application', icon: 'credit-card' },
                    { id: 'loan', name: 'Loan Application', icon: 'file-invoice-dollar' },
                    { id: 'update-account', name: 'Account Update', icon: 'user-edit' },
                    { id: 'fd', name: 'Fixed Deposit', icon: 'chart-line' },
                    { id: 'demat', name: 'Demat Account', icon: 'chart-bar' }
                ],
                documents: {
                    'new-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport-sized Photographs (2 copies)',
                        'PAN Card',
                        'Initial Deposit'
                    ],
                    'credit-card': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Passport-sized Photograph'
                    ],
                    'loan': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Property Documents'
                    ],
                    'update-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Existing Account Details'
                    ],
                    'fd': [
                        'Existing Account Details',
                        'FD Application Form',
                        'Identity Proof'
                    ],
                    'demat': [
                        'Proof of Identity',
                        'Proof of Address',
                        'PAN Card',
                        'Passport-sized Photographs',
                        'Income Proof'
                    ]
                },
                branches: ['Main Branch', 'City Branch', 'Central Branch']
            },
            'bob': {
                name: 'Bank of Baroda',
                services: [
                    { id: 'new-account', name: 'New Account Opening', icon: 'plus-circle' },
                    { id: 'credit-card', name: 'Credit Card Application', icon: 'credit-card' },
                    { id: 'loan', name: 'Loan Application', icon: 'file-invoice-dollar' },
                    { id: 'update-account', name: 'Account Update', icon: 'user-edit' },
                    { id: 'international', name: 'International Banking', icon: 'globe' },
                    { id: 'nri', name: 'NRI Services', icon: 'users' }
                ],
                documents: {
                    'new-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport-sized Photographs',
                        'PAN Card',
                        'Initial Deposit'
                    ],
                    'credit-card': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Photograph'
                    ],
                    'loan': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Property Documents'
                    ],
                    'update-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Existing Account Details'
                    ],
                    'international': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport',
                        'Visa Documents',
                        'Income Proof'
                    ],
                    'nri': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport',
                        'Visa/Residency Proof',
                        'PAN Card'
                    ]
                },
                branches: ['Main Branch', 'City Branch', 'International Branch']
            },
            'canara': {
                name: 'Canara Bank',
                services: [
                    { id: 'new-account', name: 'New Account Opening', icon: 'plus-circle' },
                    { id: 'credit-card', name: 'Credit Card Application', icon: 'credit-card' },
                    { id: 'loan', name: 'Loan Application', icon: 'file-invoice-dollar' },
                    { id: 'update-account', name: 'Account Update', icon: 'user-edit' },
                    { id: 'insurance', name: 'Insurance Services', icon: 'shield-alt' },
                    { id: 'investment', name: 'Investment Advisory', icon: 'chart-pie' }
                ],
                documents: {
                    'new-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport-sized Photographs',
                        'PAN Card',
                        'Initial Deposit'
                    ],
                    'credit-card': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Photograph'
                    ],
                    'loan': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Property Documents'
                    ],
                    'update-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Existing Account Details'
                    ],
                    'insurance': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Existing Policy Details (if any)',
                        'Medical Reports (for health insurance)'
                    ],
                    'investment': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Financial Goals Information'
                    ]
                },
                branches: ['Main Branch', 'City Branch', 'North Branch', 'South Branch']
            },
            'union': {
                name: 'Union Bank of India',
                services: [
                    { id: 'new-account', name: 'New Account Opening', icon: 'plus-circle' },
                    { id: 'credit-card', name: 'Credit Card Application', icon: 'credit-card' },
                    { id: 'loan', name: 'Loan Application', icon: 'file-invoice-dollar' },
                    { id: 'update-account', name: 'Account Update', icon: 'user-edit' },
                    { id: 'digital', name: 'Digital Banking Services', icon: 'mobile-alt' },
                    { id: 'govt', name: 'Government Scheme Services', icon: 'landmark' }
                ],
                documents: {
                    'new-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport-sized Photographs',
                        'PAN Card',
                        'Initial Deposit'
                    ],
                    'credit-card': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Photograph'
                    ],
                    'loan': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Property Documents'
                    ],
                    'update-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Existing Account Details'
                    ],
                    'digital': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Existing Account Details',
                        'Mobile Number Registered with Bank'
                    ],
                    'govt': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Certificate (if applicable)',
                        'Caste Certificate (if applicable)',
                        'Scheme Application Form'
                    ]
                },
                branches: ['Main Branch', 'City Branch', 'Digital Branch', 'Government Services Branch']
            },
            'indian': {
                name: 'Indian Overseas Bank',
                services: [
                    { id: 'new-account', name: 'New Account Opening', icon: 'plus-circle' },
                    { id: 'credit-card', name: 'Credit Card Application', icon: 'credit-card' },
                    { id: 'loan', name: 'Loan Application', icon: 'file-invoice-dollar' },
                    { id: 'update-account', name: 'Account Update', icon: 'user-edit' },
                    { id: 'forex', name: 'Foreign Exchange Services', icon: 'exchange-alt' },
                    { id: 'nri', name: 'NRI Banking Services', icon: 'users' }
                ],
                documents: {
                    'new-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport-sized Photographs',
                        'PAN Card',
                        'Initial Deposit'
                    ],
                    'credit-card': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Photograph'
                    ],
                    'loan': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Income Proof',
                        'Bank Statements',
                        'Property Documents'
                    ],
                    'update-account': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Existing Account Details'
                    ],
                    'forex': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport',
                        'Visa',
                        'Travel Tickets',
                        'Purpose of Foreign Exchange'
                    ],
                    'nri': [
                        'Proof of Identity',
                        'Proof of Address',
                        'Passport',
                        'Visa/Residency Proof',
                        'PAN Card',
                        'Overseas Address Proof'
                    ]
                },
                branches: ['Main Branch', 'City Branch', 'NRI Branch', 'Foreign Exchange Branch']
            }
        };

        let currentBank = null;
        let currentService = null;
        let selectedServiceType = null;
        let selectedDate = null;
        let selectedTime = null;
        let selectedBranch = null;
        let userType = null;
        let userPhone = null;
        let otpCountdown = null;
        
        // Section navigation functions
        function showSection(sectionId) {
            document.querySelectorAll('.section').forEach(section => {
                section.classList.remove('active-section');
            });
            
            document.getElementById(sectionId).classList.add('active-section');
        }

        // Step navigation in workflow
        const steps = document.querySelectorAll('.step');
        const stepContents = document.querySelectorAll('.step-content');
        const progressBar = document.querySelector('.progress-bar');
        let currentStep = 1;

        function updateProgress() {
            // Update step indicators
            steps.forEach((step, index) => {
                if (index + 1 < currentStep) {
                    step.classList.add('completed');
                    step.classList.remove('active');
                } else if (index + 1 === currentStep) {
                    step.classList.add('active');
                    step.classList.remove('completed');
                } else {
                    step.classList.remove('active', 'completed');
                }
            });

            // Update progress bar
            const progress = ((currentStep - 1) / (steps.length - 1)) * 100;
            progressBar.style.width = `${progress}%`;

            // Show current step content
            stepContents.forEach((content, index) => {
                if (index + 1 === currentStep) {
                    content.classList.remove('d-none');
                } else {
                    content.classList.add('d-none');
                }
            });
        }

        // User type selection - FIXED: Use event delegation
        document.getElementById('user-type-section').addEventListener('click', function(e) {
            const card = e.target.closest('.user-type-card');
            if (card) {
                document.querySelectorAll('.user-type-card').forEach(c => c.classList.remove('selected'));
                card.classList.add('selected');
                userType = card.getAttribute('data-user-type');
                
                if (userType === 'user' || userType === 'admin') {
                    showSection('auth-section');
                }
            }
        });

        // Back buttons functionality
        document.getElementById('back-to-user-type').addEventListener('click', function() {
            showSection('user-type-section');
        });
        
        document.getElementById('back-to-user-type-register').addEventListener('click', function() {
            showSection('user-type-section');
        });
        
        document.getElementById('banks-back-button').addEventListener('click', function() {
            showSection('auth-section');
        });
        
        document.getElementById('workflow-back-button').addEventListener('click', function() {
            showSection('banks-section');
        });
        
        document.getElementById('admin-back-button').addEventListener('click', function() {
            showSection('user-type-section');
        });
        
        document.getElementById('back-to-auth').addEventListener('click', function() {
            showSection('auth-section');
        });
        
        // Logout button
        document.getElementById('logout-btn').addEventListener('click', function() {
            // Reset all selections
            currentBank = null;
            currentService = null;
            selectedServiceType = null;
            selectedDate = null;
            selectedTime = null;
            selectedBranch = null;
            userType = null;
            currentStep = 1;
            
            // Hide logout button
            this.classList.add('d-none');
            
            // Show user type selection
            showSection('user-type-section');
        });

        // Authentication tabs
        document.getElementById('login-tab').addEventListener('click', function() {
            document.getElementById('login-form').classList.remove('d-none');
            document.getElementById('register-form').classList.add('d-none');
            document.getElementById('login-tab').classList.add('active');
            document.getElementById('register-tab').classList.remove('active');
        });
        
        document.getElementById('register-tab').addEventListener('click', function() {
            document.getElementById('login-form').classList.add('d-none');
            document.getElementById('register-form').classList.remove('d-none');
            document.getElementById('login-tab').classList.remove('active');
            document.getElementById('register-tab').classList.add('active');
        });
        
        // OTP functionality
        document.getElementById('send-otp-login').addEventListener('click', function() {
            userPhone = document.getElementById('login-phone').value;
            
            if (!userPhone || userPhone.length !== 10) {
                alert('Please enter a valid 10-digit mobile number');
                return;
            }
            
            // Send OTP via API
            fetch(`${API_BASE}/send-otp`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ phone: userPhone })
            })
            .then(response => response.json())
            .then(data => {
                if (data.message) {
                    showSection('otp-section');
                    startOTPCountdown();
                } else {
                    alert('Error: ' + data.error);
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Failed to send OTP. Please try again.');
            });
        });
        
        document.getElementById('send-otp-register').addEventListener('click', function() {
            const fname = document.getElementById('register-fname').value;
            const lname = document.getElementById('register-lname').value;
            const email = document.getElementById('register-email').value;
            userPhone = document.getElementById('register-phone').value;
            
            if (!fname || !lname || !email || !userPhone) {
                alert('Please fill all required fields');
                return;
            }
            
            if (userPhone.length !== 10) {
                alert('Please enter a valid 10-digit mobile number');
                return;
            }
            
            // Send OTP via API
            fetch(`${API_BASE}/send-otp`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ phone: userPhone })
            })
            .then(response => response.json())
            .then(data => {
                if (data.message) {
                    showSection('otp-section');
                    startOTPCountdown();
                } else {
                    alert('Error: ' + data.error);
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Failed to send OTP. Please try again.');
            });
        });
        
        document.getElementById('verify-otp').addEventListener('click', function() {
            const otp = document.getElementById('otp-input').value;
            
            if (!otp || otp.length !== 6) {
                alert('Please enter a valid 6-digit OTP');
                return;
            }
            
            // Verify OTP via API
            fetch(`${API_BASE}/verify-otp`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ 
                    phone: userPhone, 
                    otp: otp,
                    user_type: userType 
                }),
                credentials: 'include'
            })
            .then(response => response.json())
            .then(data => {
                if (data.message) {
                    if (userType === 'user') {
                        showSection('banks-section');
                        document.getElementById('ai-banner').classList.remove('d-none');
                        document.getElementById('logout-btn').classList.remove('d-none');
                    } else if (userType === 'admin') {
                        showSection('admin-section');
                        document.getElementById('logout-btn').classList.remove('d-none');
                    }
                } else {
                    alert('Error: ' + data.error);
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Failed to verify OTP. Please try again.');
            });
        });
        
        document.getElementById('resend-otp').addEventListener('click', function() {
            if (this.disabled) return;
            
            // Resend OTP via API
            fetch(`${API_BASE}/send-otp`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ phone: userPhone })
            })
            .then(response => response.json())
            .then(data => {
                if (data.message) {
                    startOTPCountdown();
                } else {
                    alert('Error: ' + data.error);
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Failed to resend OTP. Please try again.');
            });
        });
        
        function startOTPCountdown() {
            const countdownElement = document.getElementById('countdown');
            const resendButton = document.getElementById('resend-otp');
            let timeLeft = 120; // 2 minutes
            
            // Clear existing countdown if any
            if (otpCountdown) {
                clearInterval(otpCountdown);
            }
            
            // Disable resend button
            resendButton.disabled = true;
            
            otpCountdown = setInterval(() => {
                const minutes = Math.floor(timeLeft / 60);
                const seconds = timeLeft % 60;
                
                countdownElement.textContent = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
                
                if (timeLeft <= 0) {
                    clearInterval(otpCountdown);
                    resendButton.disabled = false;
                }
                
                timeLeft--;
            }, 1000);
        }

        // Bank selection - FIXED: Use event delegation
        document.getElementById('banks-section').addEventListener('click', function(e) {
            const card = e.target.closest('.service-card');
            if (card) {
                document.querySelectorAll('.service-card').forEach(c => c.classList.remove('selected'));
                card.classList.add('selected');
                currentBank = card.getAttribute('data-bank');
                showSection('workflow-section');
                initializeBankWorkflow(currentBank);
            }
        });

        // Initialize bank workflow based on selection
        function initializeBankWorkflow(bank) {
            const bankData = banks[bank];
            
            // Update step 1 with bank options
            const optionsContainer = document.getElementById('bank-options');
            optionsContainer.innerHTML = '';
            
            bankData.branches.forEach(branch => {
                const col = document.createElement('div');
                col.className = 'col-md-6 mb-3';
                
                col.innerHTML = `
                    <div class="card service-type-card" data-branch="${branch}">
                        <div class="card-body text-center p-4">
                            <i class="fas fa-building fa-2x text-primary mb-3"></i>
                            <h4 class="card-title">${branch}</h4>
                            <p class="card-text">${bankData.name} ${branch}</p>
                        </div>
                    </div>
                `;
                
                optionsContainer.appendChild(col);
            });
            
            // Add event listeners to branch cards - FIXED: Use event delegation
            optionsContainer.addEventListener('click', function(e) {
                const card = e.target.closest('.service-type-card');
                if (card) {
                    document.querySelectorAll('.service-type-card').forEach(c => {
                        c.classList.remove('selected');
                    });
                    card.classList.add('selected');
                    selectedBranch = card.getAttribute('data-branch');
                    
                    // Update confirmation page
                    document.getElementById('confirm-bank').textContent = bankData.name;
                    document.getElementById('confirm-branch').textContent = selectedBranch;
                }
            });
            
            // Update step 2 with service options
            const serviceOptionsContainer = document.getElementById('service-options');
            serviceOptionsContainer.innerHTML = '';
            
            bankData.services.forEach(service => {
                const col = document.createElement('div');
                col.className = 'col-md-6 mb-3';
                
                col.innerHTML = `
                    <div class="card service-type-card" data-service-type="${service.id}">
                        <div class="card-body text-center p-4">
                            <i class="fas fa-${service.icon} fa-2x text-primary mb-3"></i>
                            <h4 class="card-title">${service.name}</h4>
                        </div>
                    </div>
                `;
                
                serviceOptionsContainer.appendChild(col);
            });
            
            // Add event listeners to service type cards - FIXED: Use event delegation
            serviceOptionsContainer.addEventListener('click', function(e) {
                const card = e.target.closest('.service-type-card');
                if (card) {
                    document.querySelectorAll('#service-options .service-type-card').forEach(c => {
                        c.classList.remove('selected');
                    });
                    card.classList.add('selected');
                    selectedServiceType = card.getAttribute('data-service-type');
                    currentService = selectedServiceType;
                    
                    // Update documents list
                    const documentsList = document.getElementById('documents-list');
                    documentsList.innerHTML = '';
                    
                    bankData.documents[selectedServiceType].forEach(doc => {
                        const li = document.createElement('li');
                        li.textContent = doc;
                        documentsList.appendChild(li);
                    });
                    
                    // Also update confirmation documents
                    const confirmDocuments = document.getElementById('confirm-documents');
                    confirmDocuments.innerHTML = '';
                    
                    bankData.documents[selectedServiceType].forEach(doc => {
                        const li = document.createElement('li');
                        li.textContent = doc;
                        confirmDocuments.appendChild(li);
                    });
                    
                    // Update service name in confirmation
                    const selectedService = bankData.services.find(s => s.id === selectedServiceType);
                    if (selectedService) {
                        document.getElementById('confirm-service').textContent = selectedService.name;
                    }
                }
            });
            
            // Initialize date selection
            initializeDateSelection();
        }

        // Initialize date selection with multiple options
        function initializeDateSelection() {
            const dateButtonsContainer = document.getElementById('date-buttons');
            const calendarContainer = document.getElementById('datepicker');
            
            // Clear previous content
            dateButtonsContainer.innerHTML = '';
            calendarContainer.innerHTML = '';
            
            // Create quick date selection buttons
            const today = new Date();
            const dates = [
                { text: 'Today', date: new Date(today) },
                { text: 'Tomorrow', date: new Date(today.setDate(today.getDate() + 1)) },
                { text: 'Day After', date: new Date(today.setDate(today.getDate() + 1)) }
            ];
            
            dates.forEach((dateObj, index) => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'date-btn';
                button.textContent = dateObj.text;
                button.setAttribute('data-date', dateObj.date.toISOString().split('T')[0]);
                
                if (index === 0) {
                    button.classList.add('selected');
                    selectedDate = dateObj.date;
                    updateSelectedDateDisplay();
                    generateTimeSlots();
                }
                
                button.addEventListener('click', function() {
                    document.querySelectorAll('.date-btn').forEach(btn => {
                        btn.classList.remove('selected');
                    });
                    this.classList.add('selected');
                    selectedDate = new Date(this.getAttribute('data-date'));
                    updateSelectedDateDisplay();
                    generateTimeSlots();
                });
                
                dateButtonsContainer.appendChild(button);
            });
            
            // Create simple calendar view
            const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
            
            // Add day headers
            days.forEach(day => {
                const dayElement = document.createElement('div');
                dayElement.className = 'calendar-day text-center fw-bold';
                dayElement.textContent = day;
                calendarContainer.appendChild(dayElement);
            });
            
            // Add calendar days
            const firstDay = new Date(today);
            firstDay.setDate(firstDay.getDate() - today.getDate() + 1);
            
            for (let i = 0; i < 35; i++) {
                const currentDate = new Date(firstDay);
                currentDate.setDate(firstDay.getDate() + i);
                
                const dayElement = document.createElement('div');
                dayElement.className = 'calendar-day';
                dayElement.textContent = currentDate.getDate();
                dayElement.setAttribute('data-date', currentDate.toISOString().split('T')[0]);
                
                // Disable past dates
                if (currentDate < new Date().setHours(0, 0, 0, 0)) {
                    dayElement.classList.add('disabled');
                } else {
                    dayElement.addEventListener('click', function() {
                        document.querySelectorAll('.calendar-day:not(.disabled)').forEach(day => {
                            day.classList.remove('selected');
                        });
                        this.classList.add('selected');
                        selectedDate = new Date(this.getAttribute('data-date'));
                        updateSelectedDateDisplay();
                        generateTimeSlots();
                    });
                }
                
                calendarContainer.appendChild(dayElement);
            }
        }
        
        // Update the selected date display
        function updateSelectedDateDisplay() {
            if (selectedDate) {
                const options = { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' };
                document.getElementById('selected-date').textContent = selectedDate.toLocaleDateString('en-US', options);
                document.getElementById('confirm-date').textContent = selectedDate.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
            }
        }
        
        // Generate time slots based on selected date
        function generateTimeSlots() {
            const timeSlotsContainer = document.getElementById('time-slots');
            timeSlotsContainer.innerHTML = '';
            
            // Different time slots for different days
            let slots = [];
            const dayOfWeek = selectedDate.getDay();
            
            if (dayOfWeek === 0) { // Sunday
                slots = ['10:00 AM', '10:30 AM', '11:00 AM', '11:30 AM'];
            } else if (dayOfWeek === 6) { // Saturday
                slots = ['09:00 AM', '09:30 AM', '10:00 AM', '10:30 AM', '11:00 AM'];
            } else { // Weekdays
                slots = ['09:00 AM', '09:30 AM', '10:00 AM', '10:30 AM', '11:00 AM', '11:30 AM', '02:00 PM', '02:30 PM', '03:00 PM', '03:30 PM', '04:00 PM'];
            }
            
            slots.forEach(slot => {
                const slotElement = document.createElement('div');
                slotElement.className = 'slot-btn';
                slotElement.textContent = slot;
                slotElement.addEventListener('click', function() {
                    document.querySelectorAll('.slot-btn').forEach(s => {
                        s.classList.remove('selected');
                    });
                    this.classList.add('selected');
                    selectedTime = slot;
                    document.getElementById('confirm-time').textContent = slot;
                });
                timeSlotsContainer.appendChild(slotElement);
            });
        }

        // Next step buttons
        document.querySelectorAll('.next-step').forEach(button => {
            button.addEventListener('click', function() {
                const nextStep = parseInt(this.getAttribute('data-next'));
                
                // Validate current step before proceeding
                if (currentStep === 1 && !selectedBranch) {
                    alert('Please select a branch to continue');
                    return;
                }
                
                if (currentStep === 2 && !selectedServiceType) {
                    alert('Please select a service type to continue');
                    return;
                }
                
                if (currentStep === 3 && !document.getElementById('documents-check').checked) {
                    alert('Please confirm you have all required documents');
                    return;
                }
                
                if (currentStep === 4 && (!selectedDate || !selectedTime)) {
                    alert('Please select both date and time to continue');
                    return;
                }
                
                if (nextStep > currentStep) {
                    currentStep = nextStep;
                    updateProgress();
                }
            });
        });

        // Previous step buttons
        document.querySelectorAll('.prev-step').forEach(button => {
            button.addEventListener('click', function() {
                const prevStep = parseInt(this.getAttribute('data-prev'));
                if (prevStep < currentStep) {
                    currentStep = prevStep;
                    updateProgress();
                }
            });
        });

        // Confirm booking
        document.getElementById('confirm-booking').addEventListener('click', function() {
            // First get the bank ID from the bank name
            const bankName = document.getElementById('confirm-bank').textContent;

            // Get bank ID via API
            fetch(`${API_BASE}/bank-id/${encodeURIComponent(bankName)}`)
            .then(response => response.json())
            .then(bankData => {
                if (bankData.bank_id) {
                    // Format the appointment time correctly
                    const datePart = selectedDate.toISOString().split('T')[0];
                    const timePart = selectedTime.replace(' AM', '').replace(' PM', '');
                    const isPM = selectedTime.includes('PM');
                    let [hours, minutes] = timePart.split(':');
                    
                    // Convert to 24-hour format
                    if (isPM && hours < 12) hours = parseInt(hours) + 12;
                    if (!isPM && hours == 12) hours = 0;
                    
                    const appointmentTime = `${datePart} ${hours.toString().padStart(2, '0')}:${minutes}:00`;
                    
                    // Book appointment via API
                    return fetch(`${API_BASE}/book-appointment`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ 
                            bank_id: bankData.bank_id,
                            service_type: selectedServiceType,
                            appointment_time: appointmentTime
                        }),
                        credentials: 'include'
                    });
                } else {
                    throw new Error('Bank not found');
                }
            })
            .then(response => response.json())
            .then(data => {
                if (data.message) {
                    document.getElementById('success-token').textContent = data.token_number;
                    document.getElementById('success-datetime').textContent =
                        document.getElementById('confirm-date').textContent + ' at ' +
                        document.getElementById('confirm-time').textContent;
                    document.getElementById('success-bank').textContent =
                        document.getElementById('confirm-bank').textContent + ', ' +
                        document.getElementById('confirm-branch').textContent;
                    
                    showSection('success-section');
                    
                    // Create confetti effect
                    createConfetti();
                } else {
                    alert('Error: ' + data.error);
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Failed to book appointment. Please try again.');
            });
        });

        // New booking and view bookings from success section
        document.getElementById('new-booking').addEventListener('click', function() {
            // Reset all selections
            currentBank = null;
            currentService = null;
            selectedServiceType = null;
            selectedDate = null;
            selectedTime = null;
            selectedBranch = null;
            currentStep = 1;
            
            showSection('banks-section');
            updateProgress();
        });

        document.getElementById('view-bookings').addEventListener('click', function() {
            // Fetch user appointments via API
            fetch(`${API_BASE}/user-appointments`, {
                credentials: 'include'
            })
            .then(response => response.json())
            .then(data => {
                if (data.length > 0) {
                    let appointmentsHtml = '<h3>Your Appointments:</h3><ul>';
                    data.forEach(app => {
                        appointmentsHtml += `
                            <li>
                                ${app.bank_name} - ${app.service_type} 
                                at ${new Date(app.appointment_time).toLocaleString()}
                                (Status: ${app.status}, Token: ${app.token_number})
                            </li>
                        `;
                    });
                    appointmentsHtml += '</ul>';
                    alert(appointmentsHtml);
                } else {
                    alert('You have no appointments yet.');
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Failed to fetch appointments. Please try again.');
            });
        });

        // Create confetti effect for success
        function createConfetti() {
            const container = document.querySelector('#success-section .card-body');
            const colors = ['#0062ff', '#8a3ffc', '#198754', '#ffc107', '#dc3545'];
            
            for (let i = 0; i < 50; i++) {
                const confetti = document.createElement('div');
                confetti.className = 'confetti';
                confetti.style.left = Math.random() * 100 + '%';
                confetti.style.top = Math.random() * 100 + '%';
                confetti.style.backgroundColor = colors[Math.floor(Math.random() * colors.length)];
                confetti.style.transform = 'rotate(' + (Math.random() * 360) + 'deg)';
                container.appendChild(confetti);
                
                // Remove confetti after animation
                setTimeout(() => {
                    confetti.remove();
                }, 2000);
            }
        }

        // AI Assistant button
        document.querySelector('.assistant-chat').addEventListener('click', function() {
            alert("IBM Watson Assistant: Hello! I can help you choose the best banking service based on current wait times and your needs. How can I assist you today?");
        });
    });
</script>
</body>
</html>''')

    app.run(debug=True, port=5000)