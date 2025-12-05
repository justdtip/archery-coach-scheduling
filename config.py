from flask import Flask, jsonify, request, session, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from datetime import datetime, timedelta
from enum import Enum
import random
import hashlib
from functools import wraps
from itertools import combinations
import os

app = Flask(__name__)

# Inline Configuration - No external config file needed
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///archery_scheduling.db'  # Simplified path
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SESSION_TYPE'] = 'filesystem'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)

db = SQLAlchemy(app)
CORS(app)

# ==================== ENUMS ====================
class CoachLevel(Enum):
    TRAINEE = 0  # Can only assist, cannot run CnT
    LEVEL_1 = 1
    LEVEL_2 = 2
    LEVEL_3 = 3
    NC = 99  # Non-Coach (admin only, never scheduled)

class ProgramType(Enum):
    CNT = "Come and Try"
    BAC = "Basic Archery Course"

class ScheduleStatus(Enum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"

class UserRole(Enum):
    COACH = "coach"
    COORDINATOR = "coordinator"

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

# ==================== GREETING ENGINE ====================

class GreetingEngine:
    """Simplified, factual greeting engine."""
    
    @staticmethod
    def get_greeting(coach):
        """Generate a factual greeting based on context."""
        now = datetime.now()
        hour = now.hour
        
        if 5 <= hour < 12:
            greeting = "Good morning"
        elif 12 <= hour < 17:
            greeting = "Good afternoon"
        else:
            greeting = "Good evening"
        
        upcoming = Schedule.query.filter(
            Schedule.coach_id == coach.id,
            Schedule.date >= now.date(),
            Schedule.date <= now.date() + timedelta(days=30),
            Schedule.is_backup == False
        ).count()
        
        next_session = Schedule.query.filter(
            Schedule.coach_id == coach.id,
            Schedule.date >= now.date(),
            Schedule.is_backup == False
        ).order_by(Schedule.date).first()
        
        message = f"{greeting}, {coach.name}."
        
        if next_session:
            days_until = (next_session.date - now.date()).days
            if days_until == 0:
                message += " You're scheduled to coach today."
            elif days_until == 1:
                message += " You're scheduled to coach tomorrow."
            elif days_until <= 7:
                message += f" Your next session is on {next_session.date.strftime('%A')}."
        
        if upcoming > 0:
            message += f" {upcoming} sessions scheduled this month."
        
        return message
    
    @staticmethod
    def get_coordinator_insight(total_coaches, total_programs):
        """Return factual insights for coordinators."""
        insights = [
            f"Managing {total_coaches} active coaches across {total_programs} programs.",
            f"{total_programs} programs scheduled. {total_coaches} coaches active.",
            f"Current roster: {total_coaches} coaches. Programs running: {total_programs}."
        ]
        return random.choice(insights)

# ==================== AUTH DECORATORS ====================

def coordinator_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_role' not in session or session['user_role'] != 'coordinator':
            return jsonify({'error': 'Coordinator access required'}), 403
        return f(*args, **kwargs)
    return decorated_function

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Login required'}), 401
        return f(*args, **kwargs)
    return decorated_function

# ==================== SCHEDULING ENGINE ====================

class SchedulingEngine:
    @staticmethod
    def calculate_coaches_needed(participant_count):
        if participant_count == 0:
            return 0
        return min((participant_count + 3) // 4, 3)
    
    @staticmethod
    def is_coach_available(coach_id, date):
        unavailable = CoachAvailability.query.filter_by(
            coach_id=coach_id,
            date=date,
            is_available=False
        ).first()
        
        if unavailable:
            return False
        
        existing = Schedule.query.filter_by(
            coach_id=coach_id,
            date=date
        ).first()
        
        return existing is None
    
    @staticmethod
    def get_available_coaches(date, program_type):
        coaches = Coach.query.filter(
            Coach.is_active == True,
            Coach.level != 99
        ).all()
        available = []
        
        for coach in coaches:
            if SchedulingEngine.is_coach_available(coach.id, date):
                available.append(coach)
        
        return available
    
    @staticmethod
    def calculate_schedule_health(saturday_date):
        health = {
            'cnt': {'coverage': 100, 'issues': []},
            'bac': {'coverage': 100, 'issues': []}
        }
        
        for program_type in ['CNT', 'BAC']:
            program = Program.query.filter_by(
                type=program_type,
                start_date=saturday_date
            ).first()
            
            if not program:
                continue
                
            schedules = Schedule.query.filter_by(
                program_id=program.id,
                date=saturday_date,
                is_backup=False
            ).all()
            
            coaches_needed = SchedulingEngine.calculate_coaches_needed(
                program.participant_count
            )
            
            coverage_percent = (len(schedules) / coaches_needed * 100) if coaches_needed > 0 else 100
            health[program_type.lower()]['coverage'] = min(coverage_percent, 100)
            
            if coverage_percent < 100:
                health[program_type.lower()]['issues'].append({
                    'type': 'understaffed',
                    'message': f'Only {len(schedules)}/{coaches_needed} coaches scheduled',
                    'severity': 'high' if coverage_percent < 75 else 'medium'
                })
            
            lead_coaches = [s for s in schedules if s.is_lead]
            if program_type == 'BAC':
                if not lead_coaches:
                    health[program_type.lower()]['issues'].append({
                        'type': 'no_lead',
                        'message': 'No lead coach assigned',
                        'severity': 'high'
                    })
                elif all(s.coach.level < 2 for s in lead_coaches):
                    health[program_type.lower()]['issues'].append({
                        'type': 'unqualified_lead',
                        'message': 'Lead coach needs Level 2+',
                        'severity': 'high'
                    })
            
            total_qualified = Coach.query.filter(
                Coach.is_active == True,
                Coach.level != 99,
                Coach.level >= (1 if program_type == 'CNT' else 0)
            ).count()
            
            available_count = len(SchedulingEngine.get_available_coaches(saturday_date, program_type))
            
            if coverage_percent < 100 and total_qualified > available_count:
                health[program_type.lower()]['issues'].append({
                    'type': 'availability_constraint',
                    'message': f'Limited by availability ({available_count}/{total_qualified} available)',
                    'severity': 'info'
                })
        
        return health
    
    @staticmethod
    def reschedule_all():
        today = datetime.now().date()
        future_schedules = Schedule.query.filter(
            Schedule.date >= today,
            Schedule.status != 'confirmed'
        ).all()
        
        for schedule in future_schedules:
            db.session.delete(schedule)
        
        Program.query.filter(
            Program.start_date >= today,
            ~Program.schedules.any()
        ).delete()
        
        db.session.commit()
        SchedulingEngine.schedule_three_months()
    
    @staticmethod
    def schedule_three_months():
        today = datetime.now().date()
        
        days_until_saturday = (5 - today.weekday()) % 7
        if days_until_saturday == 0:
            days_until_saturday = 7
        next_saturday = today + timedelta(days=days_until_saturday)
        
        for week in range(13):
            saturday = next_saturday + timedelta(weeks=week)
            
            SchedulingEngine.schedule_program('CNT', saturday)
            
            existing_bac = Program.query.filter(
                Program.type == 'BAC',
                Program.start_date <= saturday,
                Program.end_date >= saturday
            ).first()
            
            if not existing_bac:
                SchedulingEngine.schedule_program('BAC', saturday)
    
    @staticmethod
    def schedule_program(program_type, start_date, participant_count=10):
        existing = Program.query.filter_by(
            type=program_type,
            start_date=start_date
        ).first()
        
        if existing:
            return existing, []
        
        if program_type == 'BAC':
            dates = [start_date + timedelta(weeks=i) for i in range(3)]
        else:
            dates = [start_date]
        
        program = Program(
            type=program_type,
            start_date=start_date,
            end_date=dates[-1],
            participant_count=participant_count
        )
        db.session.add(program)
        db.session.flush()
        
        coaches_needed = SchedulingEngine.calculate_coaches_needed(participant_count)
        scheduled_coaches = []
        
        for date in dates:
            available_coaches = SchedulingEngine.get_available_coaches(date, program_type)
            
            if program_type == 'BAC':
                high_level_coaches = [c for c in available_coaches if c.level >= 2 and c.level != 99]
                level_1_coaches = [c for c in available_coaches if c.level == 1]
                trainee_coaches = [c for c in available_coaches if c.level == 0]
                
                lead_candidates = [c for c in high_level_coaches if not c.prefer_not_lead]
                if not lead_candidates:
                    lead_candidates = high_level_coaches
            else:
                high_level_coaches = [c for c in available_coaches if c.level >= 2 and c.level != 99]
                experienced_1 = [c for c in available_coaches if c.level == 1 and c.is_experienced]
                level_1_coaches = [c for c in available_coaches if c.level == 1 and not c.is_experienced]
                trainee_coaches = []
                
                lead_candidates = [c for c in (high_level_coaches + experienced_1) if not c.prefer_not_lead]
                if not lead_candidates:
                    lead_candidates = high_level_coaches + experienced_1
            
            selected_coaches = []
            lead_coach = None
            
            if lead_candidates:
                lead_coach = random.choice(lead_candidates)
                selected_coaches.append(lead_coach)
                available_coaches.remove(lead_coach)
            
            remaining_needed = coaches_needed - len(selected_coaches)
            remaining_available = [c for c in available_coaches if c not in selected_coaches]
            remaining_available.sort(key=lambda x: x.level, reverse=True)
            
            if program_type == 'CNT':
                remaining_available = [c for c in remaining_available if c.level >= 1]
            
            while len(selected_coaches) < coaches_needed and remaining_available:
                coach = remaining_available.pop(0)
                selected_coaches.append(coach)
            
            backup_coach = None
            if remaining_available:
                backup_coach = remaining_available[0]
            
            for coach in selected_coaches:
                schedule = Schedule(
                    program_id=program.id,
                    coach_id=coach.id,
                    date=date,
                    is_lead=(coach == lead_coach),
                    is_backup=False
                )
                db.session.add(schedule)
                scheduled_coaches.append(schedule)
            
            if backup_coach:
                backup_schedule = Schedule(
                    program_id=program.id,
                    coach_id=backup_coach.id,
                    date=date,
                    is_lead=False,
                    is_backup=True
                )
                db.session.add(backup_schedule)
                scheduled_coaches.append(backup_schedule)
        
        db.session.commit()
        return program, scheduled_coaches

# ==================== API ROUTES ====================

@app.route('/api/coaching-relationships', methods=['GET'])
@login_required
def get_coaching_relationships():
    today = datetime.now().date()
    
    past_schedules = Schedule.query.filter(
        Schedule.date < today,
        Schedule.is_backup == False,
        Schedule.status != 'cancelled'
    ).all()
    
    relationships = {}
    programs_dates = {}
    
    for schedule in past_schedules:
        key = (schedule.program_id, schedule.date)
        if key not in programs_dates:
            programs_dates[key] = []
        programs_dates[key].append(schedule.coach_id)
    
    for coaches in programs_dates.values():
        for pair in combinations(sorted(coaches), 2):
            relationships[pair] = relationships.get(pair, 0) + 1
    
    active_coaches = Coach.query.filter_by(is_active=True).filter(Coach.level != 99).all()
    
    return jsonify({
        'nodes': [{'id': c.id, 'name': c.name, 'level': c.level} 
                  for c in active_coaches],
        'edges': [{'from': pair[0], 'to': pair[1], 'weight': count}
                  for pair, count in relationships.items() if count > 0]
    })

@app.route('/api/greeting', methods=['GET'])
@login_required
def get_contextual_greeting():
    coach = Coach.query.get(session['user_id'])
    
    greeting = GreetingEngine.get_greeting(coach)
    
    insight = None
    if coach.role == 'coordinator':
        total_coaches = Coach.query.filter_by(is_active=True).filter(Coach.level != 99).count()
        total_programs = Program.query.filter(Program.status != 'cancelled').count()
        insight = GreetingEngine.get_coordinator_insight(total_coaches, total_programs)
    
    return jsonify({
        'greeting': greeting,
        'insight': insight,
        'role': coach.role
    })

@app.route('/api/schedule-health/<date_str>', methods=['GET'])
@coordinator_required
def get_schedule_health(date_str):
    saturday = datetime.strptime(date_str, '%Y-%m-%d').date()
    health = SchedulingEngine.calculate_schedule_health(saturday)
    return jsonify(health)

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

@app.route('/api/coaches', methods=['GET', 'POST'])
def manage_coaches():
    if request.method == 'POST':
        if 'user_role' not in session or session['user_role'] != 'coordinator':
            return jsonify({'error': 'Coordinator access required'}), 403
            
        data = request.json
        
        existing = Coach.query.filter_by(email=data['email']).first()
        if existing:
            return jsonify({'error': 'Email already exists'}), 400
        
        coach = Coach(
            name=data['name'],
            email=data['email'],
            phone=data.get('phone'),
            level=data['level'],
            is_experienced=data.get('is_experienced', False),
            prefer_not_lead=data.get('prefer_not_lead', False),
            role=data.get('role', 'coach')
        )
        
        coach.set_password(data.get('password', 'archery123'))
        
        db.session.add(coach)
        db.session.commit()
        
        SchedulingEngine.reschedule_all()
        
        return jsonify({'id': coach.id, 'name': coach.name}), 201
    
    coaches = Coach.query.filter_by(is_active=True).all()
    return jsonify([{
        'id': c.id,
        'name': c.name,
        'email': c.email,
        'level': c.level,
        'is_experienced': c.is_experienced,
        'prefer_not_lead': c.prefer_not_lead,
        'role': c.role
    } for c in coaches])

@app.route('/api/coaches/<int:coach_id>', methods=['DELETE'])
@coordinator_required
def delete_coach(coach_id):
    coach = Coach.query.get_or_404(coach_id)
    coach.is_active = False
    db.session.commit()
    
    SchedulingEngine.reschedule_all()
    
    return jsonify({'message': 'Coach removed successfully'}), 200

@app.route('/api/availability', methods=['GET', 'POST'])
@login_required
def manage_availability():
    if request.method == 'POST':
        data = request.json
        
        coach_id = data.get('coach_id')
        if session['user_role'] != 'coordinator' and coach_id != session['user_id']:
            return jsonify({'error': 'Can only set your own availability'}), 403
        
        date = datetime.strptime(data['date'], '%Y-%m-%d').date()
        
        availability = CoachAvailability.query.filter_by(
            coach_id=coach_id,
            date=date
        ).first()
        
        if availability:
            if not availability.is_available:
                db.session.delete(availability)
                db.session.commit()
                SchedulingEngine.reschedule_all()
                return jsonify({'message': 'Marked as available', 'is_available': True}), 200
        else:
            availability = CoachAvailability(
                coach_id=coach_id,
                date=date,
                is_available=False,
                notes=data.get('notes', 'Marked unavailable')
            )
            db.session.add(availability)
        
        db.session.commit()
        SchedulingEngine.reschedule_all()
        return jsonify({'message': 'Marked as unavailable', 'is_available': False}), 200
    
    coach_id = request.args.get('coach_id')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    query = CoachAvailability.query
    
    if coach_id:
        query = query.filter_by(coach_id=coach_id)
    
    if start_date:
        start = datetime.strptime(start_date, '%Y-%m-%d').date()
        query = query.filter(CoachAvailability.date >= start)
    
    if end_date:
        end = datetime.strptime(end_date, '%Y-%m-%d').date()
        query = query.filter(CoachAvailability.date <= end)
    
    availabilities = query.all()
    
    return jsonify([{
        'coach_id': a.coach_id,
        'coach_name': a.coach.name,
        'date': a.date.isoformat(),
        'is_available': a.is_available,
        'notes': a.notes
    } for a in availabilities])

@app.route('/api/weekly-schedule/<date_str>', methods=['GET'])
@login_required
def get_weekly_schedule(date_str):
    target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    
    days_to_saturday = (5 - target_date.weekday()) % 7
    saturday = target_date + timedelta(days=days_to_saturday)
    
    schedules = Schedule.query.filter_by(date=saturday).all()
    
    cnt_schedules = []
    bac_schedules = []
    
    for schedule in schedules:
        schedule_data = {
            'id': schedule.id,
            'coach_name': schedule.coach.name,
            'coach_level': schedule.coach.level,
            'is_lead': schedule.is_lead,
            'is_backup': schedule.is_backup,
            'program_id': schedule.program_id
        }
        
        if schedule.program.type == 'CNT':
            cnt_schedules.append(schedule_data)
        else:
            bac_schedules.append(schedule_data)
    
    response = {
        'date': saturday.isoformat(),
        'cnt': cnt_schedules,
        'bac': bac_schedules
    }
    
    if session.get('user_role') == 'coordinator':
        response['health'] = SchedulingEngine.calculate_schedule_health(saturday)
    
    return jsonify(response)

@app.route('/api/programs', methods=['GET'])
@login_required
def get_programs():
    programs = Program.query.all()
    result = []
    
    for program in programs:
        schedules = Schedule.query.filter_by(program_id=program.id).all()
        result.append({
            'id': program.id,
            'type': program.type,
            'start_date': program.start_date.isoformat(),
            'end_date': program.end_date.isoformat(),
            'participant_count': program.participant_count,
            'status': program.status,
            'schedules': [{
                'id': s.id,
                'coach_name': s.coach.name,
                'coach_level': s.coach.level,
                'date': s.date.isoformat(),
                'is_lead': s.is_lead,
                'is_backup': s.is_backup
            } for s in schedules]
        })
    
    return jsonify(result)

@app.route('/api/generate-schedules', methods=['POST'])
@coordinator_required
def generate_schedules():
    try:
        SchedulingEngine.schedule_three_months()
        return jsonify({'message': 'Schedules generated for next 3 months'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/')
def index():
    """Serve the main HTML page."""
    # Check if index.html exists in static directory
    static_file = os.path.join(app.root_path, 'static', 'index.html')
    if os.path.exists(static_file):
        return app.send_static_file('index.html')
    else:
        return """
        <!DOCTYPE html>
        <html>
        <head><title>Frankston Archery Club</title></head>
        <body>
            <h1>Frankston Archery Club Scheduling System</h1>
            <p>Setup Required:</p>
            <ol>
                <li>Create a 'static' directory in the same folder as app.py</li>
                <li>Copy index.html to the static/ directory</li>
                <li>Restart the application</li>
            </ol>
            <p>API is running at <a href="/api/current-user">/api/</a></p>
        </body>
        </html>
        """, 200

@app.route('/api/init', methods=['POST'])
def init_database():
    db.create_all()
    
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
    
    return jsonify({'message': 'Database initialized successfully'}), 200

# ==================== INITIALIZATION ====================

# Create database tables when the application starts
with app.app_context():
    # Create all database tables
    db.create_all()
    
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
        print("✅ Default coordinator created")
        print("   Email: admin@frankstonarchery.com")
        print("   Password: admin123")
    
    print("✅ Database initialized")
    print("✅ Server ready to start")
    print("")
    print("Access the application at: http://localhost:5000")
    print("")

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)