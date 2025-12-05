#!/usr/bin/env python3
"""
Frankston Archery Club Scheduling System
Fixed version with explicit database path handling
"""

from flask import Flask, jsonify, request, session
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from datetime import datetime, timedelta
import random
import hashlib
from functools import wraps
from itertools import combinations
import os
import sys

print("Starting Frankston Archery Club Scheduling System...")
print(f"Python version: {sys.version}")
print(f"Current directory: {os.getcwd()}")

# Create Flask app
app = Flask(__name__)

# ==================== DATABASE CONFIGURATION ====================
# Try multiple database locations to find one that works
def get_database_uri():
    """Find a working database location"""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Option 1: Instance directory (preferred)
    instance_dir = os.path.join(current_dir, 'instance')
    if not os.path.exists(instance_dir):
        try:
            os.makedirs(instance_dir)
            print(f"✓ Created instance directory: {instance_dir}")
        except Exception as e:
            print(f"✗ Could not create instance directory: {e}")
    
    if os.path.exists(instance_dir) and os.access(instance_dir, os.W_OK):
        db_path = os.path.join(instance_dir, 'archery_scheduling.db')
        print(f"✓ Using database path: {db_path}")
        return f'sqlite:///{db_path}'
    
    # Option 2: Current directory
    if os.access(current_dir, os.W_OK):
        db_path = os.path.join(current_dir, 'archery_scheduling.db')
        print(f"✓ Using database path: {db_path}")
        return f'sqlite:///{db_path}'
    
    # Option 3: Temp directory (last resort)
    db_path = '/tmp/archery_scheduling.db'
    print(f"⚠️  Using temp database path: {db_path}")
    print("   Note: Data will be lost on system restart!")
    return f'sqlite:///{db_path}'

# Configure Flask
app.config['SECRET_KEY'] = 'dev-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = get_database_uri()
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SESSION_TYPE'] = 'filesystem'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)

print(f"Database URI: {app.config['SQLALCHEMY_DATABASE_URI']}")

# Initialize extensions
try:
    db = SQLAlchemy(app)
    CORS(app)
    print("✓ Flask extensions initialized")
except Exception as e:
    print(f"✗ Error initializing Flask extensions: {e}")
    sys.exit(1)

# ==================== DATABASE MODELS ====================

class Coach(db.Model):
    __tablename__ = 'coaches'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    level = db.Column(db.Integer, nullable=False)
    is_experienced = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    prefer_not_lead = db.Column(db.Boolean, default=False)
    password_hash = db.Column(db.String(64))
    role = db.Column(db.String(20), default='coach')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    schedules = db.relationship('Schedule', back_populates='coach', cascade='all, delete-orphan')
    availabilities = db.relationship('CoachAvailability', back_populates='coach', cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = hashlib.sha256(password.encode()).hexdigest()
    
    def check_password(self, password):
        return self.password_hash == hashlib.sha256(password.encode()).hexdigest()

class Program(db.Model):
    __tablename__ = 'programs'
    
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    participant_count = db.Column(db.Integer, default=10)
    status = db.Column(db.String(20), default='scheduled')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    schedules = db.relationship('Schedule', back_populates='program', cascade='all, delete-orphan')

class Schedule(db.Model):
    __tablename__ = 'schedules'
    
    id = db.Column(db.Integer, primary_key=True)
    program_id = db.Column(db.Integer, db.ForeignKey('programs.id'), nullable=False)
    coach_id = db.Column(db.Integer, db.ForeignKey('coaches.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    is_lead = db.Column(db.Boolean, default=False)
    is_backup = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(20), default='scheduled')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    modified_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    program = db.relationship('Program', back_populates='schedules')
    coach = db.relationship('Coach', back_populates='schedules')
    
    __table_args__ = (
        db.UniqueConstraint('coach_id', 'date', 'program_id', name='unique_coach_date_program'),
    )

class CoachAvailability(db.Model):
    __tablename__ = 'coach_availabilities'
    
    id = db.Column(db.Integer, primary_key=True)
    coach_id = db.Column(db.Integer, db.ForeignKey('coaches.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    is_available = db.Column(db.Boolean, default=False)
    notes = db.Column(db.Text)
    
    coach = db.relationship('Coach', back_populates='availabilities')
    
    __table_args__ = (
        db.UniqueConstraint('coach_id', 'date', name='unique_coach_date_availability'),
    )

class ScheduleOverride(db.Model):
    __tablename__ = 'schedule_overrides'
    
    id = db.Column(db.Integer, primary_key=True)
    original_schedule_id = db.Column(db.Integer, db.ForeignKey('schedules.id'))
    new_coach_id = db.Column(db.Integer, db.ForeignKey('coaches.id'))
    date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.Text)
    created_by = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ==================== AUTH DECORATORS ====================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Login required'}), 401
        return f(*args, **kwargs)
    return decorated_function

def coordinator_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_role' not in session or session['user_role'] != 'coordinator':
            return jsonify({'error': 'Coordinator access required'}), 403
        return f(*args, **kwargs)
    return decorated_function

# ==================== BASIC ROUTES ====================

@app.route('/')
def index():
    """Main page"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Frankston Archery Club</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; }
            .status { background: #e7f3e7; padding: 20px; border-radius: 5px; }
            .error { background: #fce4e4; }
            code { background: #f4f4f4; padding: 2px 5px; border-radius: 3px; }
        </style>
    </head>
    <body>
        <h1>Frankston Archery Club Scheduling System</h1>
        <div class="status">
            <h2>✅ System is Running</h2>
            <p>API endpoints are available at:</p>
            <ul>
                <li><a href="/api/test">/api/test</a> - Test the API</li>
                <li><a href="/api/current-user">/api/current-user</a> - Check login status</li>
            </ul>
            <h3>Default Login:</h3>
            <p>Email: <code>admin@frankstonarchery.com</code><br>
            Password: <code>admin123</code></p>
        </div>
        <h3>Setup Instructions:</h3>
        <ol>
            <li>Place the HTML interface file in: <code>static/index.html</code></li>
            <li>The database has been created automatically</li>
            <li>Access the full interface at <a href="/static/index.html">/static/index.html</a></li>
        </ol>
    </body>
    </html>
    """

@app.route('/api/test')
def test_api():
    """Test endpoint to verify API is working"""
    return jsonify({
        'status': 'ok',
        'message': 'API is working',
        'timestamp': datetime.now().isoformat(),
        'database': app.config['SQLALCHEMY_DATABASE_URI'].replace('sqlite:///', '')
    })

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    email = data.get('email')
    password = data.get('password')
    
    coach = Coach.query.filter_by(email=email).first()
    
    if coach and coach.check_password(password):
        session['user_id'] = coach.id
        session['user_role'] = coach.role
        session['user_name'] = coach.name
        
        return jsonify({
            'id': coach.id,
            'name': coach.name,
            'role': coach.role,
            'email': coach.email
        }), 200
    
    return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out successfully'}), 200

@app.route('/api/current-user', methods=['GET'])
def current_user():
    if 'user_id' in session:
        coach = Coach.query.get(session['user_id'])
        if coach:
            return jsonify({
                'id': coach.id,
                'name': coach.name,
                'role': coach.role,
                'email': coach.email
            }), 200
    return jsonify({'error': 'Not logged in'}), 401

@app.route('/api/coaches', methods=['GET'])
@login_required
def get_coaches():
    coaches = Coach.query.filter_by(is_active=True).all()
    return jsonify([{
        'id': c.id,
        'name': c.name,
        'email': c.email,
        'level': c.level,
        'role': c.role
    } for c in coaches])

# Static file serving for the HTML interface
@app.route('/static/<path:filename>')
def serve_static(filename):
    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
    if os.path.exists(os.path.join(static_dir, filename)):
        return app.send_static_file(filename)
    else:
        return f"File not found: {filename}", 404

# ==================== DATABASE INITIALIZATION ====================

def init_database():
    """Initialize the database with tables and default data"""
    try:
        print("\nInitializing database...")
        
        # Create all tables
        db.create_all()
        print("✓ Database tables created")
        
        # Check if default coordinator exists
        coordinator = Coach.query.filter_by(role='coordinator').first()
        if not coordinator:
            default_coord = Coach(
                name='Admin',
                email='admin@frankstonarchery.com',
                level=3,
                role='coordinator',
                is_active=True
            )
            default_coord.set_password('admin123')
            db.session.add(default_coord)
            db.session.commit()
            print("✓ Default coordinator created")
            print("  Email: admin@frankstonarchery.com")
            print("  Password: admin123")
        else:
            print("✓ Coordinator account exists")
        
        # Test database connection
        coach_count = Coach.query.count()
        print(f"✓ Database connection verified ({coach_count} coaches in system)")
        
        return True
        
    except Exception as e:
        print(f"\n✗ Database initialization failed: {e}")
        print("\nTroubleshooting:")
        print("1. Check if the database file is writable")
        print("2. Try deleting the database file and running again")
        print("3. Check SQLAlchemy version: pip show SQLAlchemy")
        return False

# ==================== MAIN EXECUTION ====================

if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("FRANKSTON ARCHERY CLUB - SCHEDULING SYSTEM")
    print("=" * 60)
    
    # Initialize database within app context
    with app.app_context():
        if init_database():
            print("\n✅ System ready!")
            print("-" * 60)
            print("Starting Flask server...")
            print("Access the application at: http://localhost:5000")
            print("Press Ctrl+C to stop the server")
            print("-" * 60 + "\n")
            
            # Run the Flask app
            app.run(debug=True, host='0.0.0.0', port=5000)
        else:
            print("\n❌ Failed to initialize system")
            print("Please check the error messages above")
            sys.exit(1)