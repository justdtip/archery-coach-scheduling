#!/usr/bin/env python3
"""
Frankston Archery Club Scheduling System
Dynamic HTML version using Flask templates
"""

from flask import Flask, render_template, request, session, redirect, url_for, flash, jsonify, abort
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from datetime import datetime, timedelta, date
import calendar
import hashlib
from functools import wraps
from itertools import combinations
from sqlalchemy import and_, or_, inspect, text
from dataclasses import dataclass
from typing import Optional, Set, Dict, List
import os
import sys

from notification_service import NotificationMessage, notification_service

print("Starting Frankston Archery Club Scheduling System (Dynamic HTML)...")
print(f"Python version: {sys.version}")
print(f"Current directory: {os.getcwd()}")

# Create Flask app
app = Flask(__name__)

# ==================== DATABASE CONFIGURATION ====================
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
# Define models directly to avoid SQLAlchemy instance conflicts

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
    do_not_schedule = db.Column(db.Boolean, default=False)
    password_hash = db.Column(db.String(64))
    role = db.Column(db.String(20), default='coach')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    schedules = db.relationship('Schedule', back_populates='coach', cascade='all, delete-orphan')
    availabilities = db.relationship('CoachAvailability', back_populates='coach', cascade='all, delete-orphan')
    roles = db.relationship('UserRole', foreign_keys='UserRole.coach_id', back_populates='coach', cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = hashlib.sha256(password.encode()).hexdigest()
    
    def check_password(self, password):
        return self.password_hash == hashlib.sha256(password.encode()).hexdigest()
    
    def has_role(self, role_type):
        """Check if coach has a specific role"""
        return any(r.role_type == role_type and r.is_active for r in self.roles)
    
    def get_active_roles(self):
        """Get all active roles for this coach"""
        return [r.role_type for r in self.roles if r.is_active]
    
    def is_coordinator(self):
        """Check if coach has coordinator privileges"""
        return self.has_role('coordinator') or self.role == 'coordinator'
    
    def is_admin(self):
        """Check if coach has admin privileges"""
        return self.has_role('admin') or self.role == 'coordinator'
    
    def can_manage_coaches(self):
        """Check if coach can manage other coaches"""
        return self.is_coordinator() or self.is_admin()
    
    def can_approve_applications(self):
        """Check if coach can approve coach applications"""
        return self.is_coordinator() or self.is_admin()
    
    def can_promote_coaches(self):
        """Check if coach can promote other coaches"""
        return self.is_coordinator() or self.is_admin()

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
    available_for_cnt = db.Column(db.Boolean, default=True)
    available_for_bac = db.Column(db.Boolean, default=True)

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


@dataclass
class ScheduleChange:
    program_type: str
    program_name: str
    date: date
    role: str
    old_coach_name: str
    old_coach_email: str | None
    new_coach_name: str | None
    new_coach_email: str | None
    status: str  # 'reassigned', 'assigned', or 'unfilled'

class UserRole(db.Model):
    """Access control roles for coaches"""
    __tablename__ = 'user_roles'
    
    id = db.Column(db.Integer, primary_key=True)
    coach_id = db.Column(db.Integer, db.ForeignKey('coaches.id'), nullable=False)
    role_type = db.Column(db.String(50), nullable=False)  # 'coach', 'coordinator', 'admin'
    granted_by = db.Column(db.Integer, db.ForeignKey('coaches.id'))
    granted_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    coach = db.relationship('Coach', foreign_keys=[coach_id], back_populates='roles')
    granted_by_coach = db.relationship('Coach', foreign_keys=[granted_by])
    
    __table_args__ = (
        db.UniqueConstraint('coach_id', 'role_type', name='unique_coach_role'),
    )

class CoachApplication(db.Model):
    """Applications from prospective coaches"""
    __tablename__ = 'coach_applications'
    
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(100), nullable=False, unique=True)
    phone = db.Column(db.String(20))
    date_of_birth = db.Column(db.Date)
    
    # Application details
    archery_experience = db.Column(db.Text)
    coaching_experience = db.Column(db.Text)
    availability_notes = db.Column(db.Text)
    motivation = db.Column(db.Text)
    references = db.Column(db.Text)
    
    # Status tracking
    status = db.Column(db.String(20), default='pending')  # 'pending', 'approved', 'rejected'
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('coaches.id'))
    review_notes = db.Column(db.Text)
    
    reviewer = db.relationship('Coach', foreign_keys=[reviewed_by])

class CoachPromotion(db.Model):
    """Track coach level promotions and role changes"""
    __tablename__ = 'coach_promotions'
    
    id = db.Column(db.Integer, primary_key=True)
    coach_id = db.Column(db.Integer, db.ForeignKey('coaches.id'), nullable=False)
    from_level = db.Column(db.Integer)
    to_level = db.Column(db.Integer)
    promotion_type = db.Column(db.String(20))  # 'level', 'experience', 'role'
    reason = db.Column(db.Text)
    
    requested_by = db.Column(db.Integer, db.ForeignKey('coaches.id'))
    approved_by = db.Column(db.Integer, db.ForeignKey('coaches.id'))
    requested_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='pending')  # 'pending', 'approved', 'rejected'
    
    coach = db.relationship('Coach', foreign_keys=[coach_id])
    requester = db.relationship('Coach', foreign_keys=[requested_by])
    approver = db.relationship('Coach', foreign_keys=[approved_by])

# ==================== SCHEDULING ENGINE ====================
class SchedulingEngine:
    @staticmethod
    def calculate_coaches_needed(participant_count):
        if participant_count == 0:
            return 0
        return min((participant_count + 3) // 4, 3)
    
    @staticmethod
    def is_coach_available(coach_id, date, program_type, ignore_schedule_id=None):
        coach = Coach.query.get(coach_id)
        if not coach or not coach.is_active or coach.do_not_schedule or coach.level == 99:
            return False

        availability = CoachAvailability.query.filter_by(
            coach_id=coach_id,
            date=date
        ).first()

        if availability:
            if availability.available_for_cnt is not None and availability.available_for_bac is not None:
                if program_type == 'CNT' and not availability.available_for_cnt:
                    return False
                if program_type == 'BAC' and not availability.available_for_bac:
                    return False
            else:
                if not availability.is_available:
                    return False

        conflict_query = Schedule.query.filter(
            Schedule.coach_id == coach_id,
            Schedule.date == date,
            Schedule.status != 'cancelled'
        )
        if ignore_schedule_id:
            conflict_query = conflict_query.filter(Schedule.id != ignore_schedule_id)

        conflict = conflict_query.first()
        return conflict is None
    
    @staticmethod
    def get_available_coaches(date, program_type, exclude_ids=None):
        coaches = Coach.query.filter(
            Coach.is_active == True,
            Coach.level != 99,
            Coach.do_not_schedule == False
        ).all()
        available = []

        exclude_ids = set(exclude_ids or [])
        for coach in coaches:
            if coach.id in exclude_ids:
                continue
            if SchedulingEngine.is_coach_available(coach.id, date, program_type):
                available.append(coach)

        return available

    @staticmethod
    def has_recent_non_backup_assignment(coach_id, date, last_assignment_map):
        last_date = last_assignment_map.get(coach_id)
        if not last_date:
            return False
        return (date - last_date).days <= 7

    @staticmethod
    def build_last_assignment_map(before_date: date) -> Dict[int, date]:
        """Build a map of the most recent assignment prior to the given date."""
        history = Schedule.query.filter(
            Schedule.date < before_date,
            Schedule.status != 'cancelled',
            Schedule.is_backup == False
        ).all()

        last_assignment_map: Dict[int, date] = {}
        for record in history:
            if record.coach_id:
                previous = last_assignment_map.get(record.coach_id)
                if not previous or record.date > previous:
                    last_assignment_map[record.coach_id] = record.date

        return last_assignment_map

    @staticmethod
    def _assign_program(session_date, program_type, last_assignment_map, occupied_ids, program):
        participant_count = program.participant_count
        coaches_needed = SchedulingEngine.calculate_coaches_needed(participant_count)

        scheduled = []

        available = SchedulingEngine.get_available_coaches(
            session_date,
            program_type,
            exclude_ids=occupied_ids
        )

        def sort_key(coach):
            return (coach.level, coach.is_experienced, not coach.prefer_not_lead)

        def pick_candidate(candidates, allow_consecutive=False):
            if not candidates:
                return None
            eligible = []
            for c in candidates:
                if allow_consecutive or not SchedulingEngine.has_recent_non_backup_assignment(c.id, session_date, last_assignment_map):
                    eligible.append(c)
            if not eligible:
                eligible = candidates
            eligible = sorted(eligible, key=sort_key, reverse=True)
            return eligible[0]

        # Lead coach
        lead_allow_consecutive = (program_type == 'BAC')
        lead_candidate = pick_candidate(available, allow_consecutive=lead_allow_consecutive)

        if lead_candidate:
            available = [c for c in available if c.id != lead_candidate.id]
            schedule = Schedule(
                program_id=program.id,
                coach_id=lead_candidate.id,
                date=session_date,
                is_lead=True,
                is_backup=False
            )
            db.session.add(schedule)
            scheduled.append(schedule)
            occupied_ids.add(lead_candidate.id)
            last_assignment_map[lead_candidate.id] = session_date

        # Assistant coaches
        while len([s for s in scheduled if not s.is_backup]) < coaches_needed and available:
            assistant = pick_candidate(available, allow_consecutive=False)
            if not assistant:
                assistant = available[0]
            available = [c for c in available if c.id != assistant.id]
            schedule = Schedule(
                program_id=program.id,
                coach_id=assistant.id,
                date=session_date,
                is_lead=False,
                is_backup=False
            )
            db.session.add(schedule)
            scheduled.append(schedule)
            occupied_ids.add(assistant.id)
            last_assignment_map[assistant.id] = session_date

        # Backup
        backup_candidates = [c for c in available if c.id not in occupied_ids]
        backup_candidate = pick_candidate(backup_candidates, allow_consecutive=True)
        if backup_candidate:
            schedule = Schedule(
                program_id=program.id,
                coach_id=backup_candidate.id,
                date=session_date,
                is_lead=False,
                is_backup=True
            )
            db.session.add(schedule)
            scheduled.append(schedule)
            occupied_ids.add(backup_candidate.id)

        return scheduled

    @staticmethod
    def rebalance_program_session(
        session_date: date,
        program: Program,
        occupied_ids: Set[int],
        last_assignment_map: Dict[int, date]
    ) -> List[Schedule]:
        """Rebuild the assignments for a single program session."""
        existing_assignments = Schedule.query.filter(
            Schedule.program_id == program.id,
            Schedule.date == session_date,
            Schedule.status != 'cancelled'
        ).all()

        for assignment in existing_assignments:
            db.session.delete(assignment)
        db.session.flush()

        scheduled = SchedulingEngine._assign_program(
            session_date,
            program.type,
            last_assignment_map,
            set(occupied_ids),
            program
        )

        return scheduled

    @staticmethod
    def find_replacement(schedule):
        program = schedule.program
        date = schedule.date
        program_type = program.type

        current_assignments = Schedule.query.filter(
            Schedule.program_id == program.id,
            Schedule.date == date
        ).all()

        exclude_ids = {s.coach_id for s in current_assignments}
        available_coaches = SchedulingEngine.get_available_coaches(
            date,
            program_type,
            exclude_ids=exclude_ids
        )

        if not available_coaches:
            return None

        def sort_key(coach):
            return (coach.level, 1 if coach.is_experienced else 0)

        if schedule.is_lead:
            if program_type == 'BAC':
                high_level = [c for c in available_coaches if c.level >= 2 and c.level != 99]
                lead_candidates = [c for c in high_level if not c.prefer_not_lead] or high_level
            else:
                high_level = [c for c in available_coaches if c.level >= 2 and c.level != 99]
                experienced_1 = [c for c in available_coaches if c.level == 1 and c.is_experienced]
                lead_candidates = [c for c in (high_level + experienced_1) if not c.prefer_not_lead]
                if not lead_candidates:
                    lead_candidates = high_level + experienced_1

            lead_candidates.sort(key=sort_key, reverse=True)
            return lead_candidates[0] if lead_candidates else None

        candidates = available_coaches

        if program_type == 'CNT':
            candidates = [c for c in candidates if c.level >= 1]

        candidates.sort(key=sort_key, reverse=True)

        return candidates[0] if candidates else None
    
    @staticmethod
    def schedule_three_months():
        today = datetime.now().date()

        # Calculate first Saturday from today onward
        days_until_saturday = (5 - today.weekday()) % 7
        if days_until_saturday == 0:
            days_until_saturday = 7
        first_future_saturday = today + timedelta(days=days_until_saturday)

        # Build map of last assignments for fairness
        last_assignment_map: dict[int, date] = {}
        historic_assignments = Schedule.query.filter(
            Schedule.date < first_future_saturday,
            Schedule.status != 'cancelled',
            Schedule.is_backup == False
        ).all()
        for assignment in historic_assignments:
            if assignment.coach_id:
                last_assignment_map[assignment.coach_id] = max(
                    last_assignment_map.get(assignment.coach_id, assignment.date),
                    assignment.date
                )

        # Remove existing future programs/schedules
        Schedule.query.filter(Schedule.date >= first_future_saturday).delete()
        Program.query.filter(Program.start_date >= first_future_saturday).delete()
        db.session.commit()

        # Determine BAC start dates (first Saturday of each of next 3 months)
        start_dates = []
        start_dates = []
        month_cursor = today.replace(day=1)
        while len(start_dates) < 3:
            candidate = month_cursor
            while candidate.weekday() != 5:
                candidate += timedelta(days=1)
            if candidate >= first_future_saturday:
                start_dates.append(candidate)
            # advance to first day of next month
            next_month = (month_cursor.month % 12) + 1
            next_year = month_cursor.year + (month_cursor.month // 12)
            month_cursor = date(next_year, next_month, 1)

        # Build schedule plan: for each Saturday list programs to schedule
        schedule_plan: dict[date, list[dict]] = {}

        # Create CNT programs for each Saturday in horizon
        for week in range(13):
            saturday = first_future_saturday + timedelta(weeks=week)
            cnt_program = Program(
                type='CNT',
                start_date=saturday,
                end_date=saturday,
                participant_count=10
            )
            db.session.add(cnt_program)
            db.session.flush()
            schedule_plan.setdefault(saturday, []).append({'type': 'CNT', 'program': cnt_program})

        # Create BAC rotations
        for start in start_dates:
            bac_program = Program(
                type='BAC',
                start_date=start,
                end_date=start + timedelta(weeks=2),
                participant_count=10
            )
            db.session.add(bac_program)
            db.session.flush()

            bac_dates = [start + timedelta(weeks=i) for i in range(3)]
            for session_date in bac_dates:
                if session_date >= first_future_saturday:
                    schedule_plan.setdefault(session_date, []).append({'type': 'BAC', 'program': bac_program})

        scheduled = []
        for session_date in sorted(schedule_plan.keys()):
            program_types = schedule_plan[session_date]
            occupied_ids = set()
            # Schedule BAC first for the day
            for program_info in sorted(program_types, key=lambda p: 0 if p['type'] == 'BAC' else 1):
                scheduled.extend(
                    SchedulingEngine._assign_program(
                        session_date,
                        program_info['type'],
                        last_assignment_map,
                        occupied_ids,
                        program_info['program']
                    )
                )

        db.session.commit()
        return "Schedules generated for next 3 months"
    
    @staticmethod
    def schedule_program(program_type, start_date, participant_count=10):
        program = Program.query.filter_by(
            type=program_type,
            start_date=start_date
        ).first()

        if program:
            if program_type == 'BAC':
                dates = []
                current = program.start_date
                while current <= program.end_date:
                    dates.append(current)
                    current += timedelta(weeks=1)
            else:
                dates = [program.start_date]
        else:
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

        # Track last non-backup assignment for fairness
        history = Schedule.query.filter(
            Schedule.date < dates[0],
            Schedule.status != 'cancelled',
            Schedule.is_backup == False
        ).all()
        last_assignment_map = {}
        for record in history:
            if record.coach_id:
                last_assignment_map[record.coach_id] = record.date

        for date in dates:
            existing_schedules = Schedule.query.filter(
                Schedule.program_id == program.id,
                Schedule.date == date,
                Schedule.status != 'cancelled'
            ).all()

            active_assignments = []
            backups = []

            for schedule in existing_schedules:
                if not schedule.coach:
                    db.session.delete(schedule)
                    continue

                available = SchedulingEngine.is_coach_available(
                    schedule.coach_id,
                    date,
                    program_type,
                    ignore_schedule_id=schedule.id
                )

                fairness_allowed = True
                if available and not schedule.is_backup:
                    if not (program_type == 'BAC' and schedule.is_lead):
                        if SchedulingEngine.has_recent_non_backup_assignment(schedule.coach_id, date, last_assignment_map):
                            fairness_allowed = False

                if available and fairness_allowed:
                    if schedule.is_backup:
                        backups.append(schedule)
                    else:
                        active_assignments.append(schedule)
                        last_assignment_map[schedule.coach_id] = date
                else:
                    db.session.delete(schedule)

            # Ensure only one lead among the active assignments
            lead_assignment = next((s for s in active_assignments if s.is_lead), None)
            if lead_assignment:
                active_assignments.remove(lead_assignment)
                active_assignments.sort(key=lambda s: s.coach.level, reverse=True)
                active_assignments = [lead_assignment] + active_assignments
            else:
                active_assignments.sort(key=lambda s: s.coach.level, reverse=True)

            # Trim to required number of active assignments
            while len(active_assignments) > coaches_needed:
                schedule_to_remove = active_assignments.pop()
                db.session.delete(schedule_to_remove)

            assigned_ids = {s.coach_id for s in active_assignments}
            available_coaches = SchedulingEngine.get_available_coaches(date, program_type, exclude_ids=assigned_ids)

            def choose_lead(candidates):
                if not candidates:
                    return None
                eligible = []
                for c in candidates:
                    if program_type == 'BAC':
                        eligible.append(c)
                    else:
                        if not SchedulingEngine.has_recent_non_backup_assignment(c.id, date, last_assignment_map):
                            eligible.append(c)
                if not eligible:
                    eligible = candidates
                ranked = sorted(
                    eligible,
                    key=lambda c: (c.level, c.is_experienced, not c.prefer_not_lead),
                    reverse=True
                )
                return ranked[0]

            if not any(s.is_lead for s in active_assignments):
                lead_candidate = choose_lead(available_coaches)
                if lead_candidate:
                    available_coaches.remove(lead_candidate)
                    schedule = Schedule(
                        program_id=program.id,
                        coach_id=lead_candidate.id,
                        date=date,
                        is_lead=True,
                        is_backup=False
                    )
                    db.session.add(schedule)
                    active_assignments.insert(0, schedule)
                    last_assignment_map[lead_candidate.id] = date

            # Fill remaining assistant slots
            active_assignments = sorted(active_assignments, key=lambda s: (
                not s.is_lead,
                s.coach.level if s.coach else 0,
                s.coach.is_experienced if s.coach else False
            ), reverse=True)
            filtered_candidates = []
            fairness_blocked = []
            for c in available_coaches:
                if SchedulingEngine.has_recent_non_backup_assignment(c.id, date, last_assignment_map):
                    fairness_blocked.append(c)
                else:
                    filtered_candidates.append(c)

            candidate_pool = filtered_candidates if filtered_candidates else fairness_blocked

            while len(active_assignments) < coaches_needed and candidate_pool:
                ranked = sorted(candidate_pool, key=lambda c: (c.level, c.is_experienced), reverse=True)
                next_coach = ranked[0]
                candidate_pool = [c for c in candidate_pool if c.id != next_coach.id]
                available_coaches = [c for c in available_coaches if c.id != next_coach.id]
                schedule = Schedule(
                    program_id=program.id,
                    coach_id=next_coach.id,
                    date=date,
                    is_lead=False,
                    is_backup=False
                )
                db.session.add(schedule)
                active_assignments.append(schedule)
                last_assignment_map[next_coach.id] = date

            # Update lead flag: ensure only first entry is lead
            if active_assignments:
                active_assignments[0].is_lead = True
                for assignment in active_assignments[1:]:
                    assignment.is_lead = False

            # Manage backup (only one allowed)
            valid_backups = [
                b for b in backups
                if SchedulingEngine.is_coach_available(b.coach_id, date, program_type, ignore_schedule_id=b.id)
            ]
            backup_assignment = valid_backups[0] if valid_backups else None
            for extra_backup in valid_backups[1:]:
                db.session.delete(extra_backup)

            if not backup_assignment and available_coaches:
                ranked = sorted(available_coaches, key=lambda c: (c.level, c.is_experienced), reverse=True)
                backup_candidate = ranked[0]
                available_coaches = [c for c in available_coaches if c.id != backup_candidate.id]
                schedule = Schedule(
                    program_id=program.id,
                    coach_id=backup_candidate.id,
                    date=date,
                    is_lead=False,
                    is_backup=True
                )
                db.session.add(schedule)
                backups = [schedule]
            elif backup_assignment:
                backup_assignment.is_backup = True
                backups = [backup_assignment]
            else:
                backups = []

            scheduled_coaches.extend(active_assignments + backups)

        db.session.commit()
        return program, scheduled_coaches

# ==================== AUTH DECORATORS ====================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def coordinator_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user_id = session.get('user_id')
        if not user_id:
            flash('Coordinator access required', 'error')
            return redirect(url_for('login'))

        coach = Coach.query.get(user_id)
        if not coach or not (coach.is_coordinator() or coach.has_role('admin')):
            flash('Coordinator access required', 'error')
            return redirect(url_for('dashboard'))

        if coach.is_coordinator():
            session['user_role'] = 'coordinator'
        elif coach.has_role('admin'):
            session['user_role'] = 'admin'
        else:
            session['user_role'] = coach.role

        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user_id = session.get('user_id')
        if not user_id:
            flash('Administrator access required', 'error')
            return redirect(url_for('login'))

        coach = Coach.query.get(user_id)
        if not coach:
            abort(403)

        is_admin = coach.has_role('admin') or coach.role == 'admin'
        if not is_admin:
            flash('Administrator access required', 'error')
            return redirect(url_for('dashboard'))

        session['user_role'] = 'admin'

        return f(*args, **kwargs)
    return decorated_function

# ==================== ROLE MANAGEMENT HELPERS ====================

def _apply_role_updates(coach, coordinator_selected, admin_selected, session_user_id, enforce_minimum=True):
    """Apply coordinator/admin role updates to a coach.

    Returns (True, None) on success or (False, error_message) on failure.
    """

    was_coordinator = coach.is_coordinator()

    if coordinator_selected:
        coach.role = 'coordinator'
    else:
        if was_coordinator and enforce_minimum:
            other_coordinators = Coach.query.filter(
                Coach.id != coach.id,
                Coach.is_active == True,
                or_(
                    Coach.role == 'coordinator',
                    Coach.roles.any(and_(UserRole.role_type == 'coordinator', UserRole.is_active == True))
                )
            ).count()

            if other_coordinators == 0:
                return False, 'At least one active coordinator is required.'

        if coach.role == 'coordinator':
            coach.role = 'coach'

    def set_role(role_type, enabled):
        record = UserRole.query.filter_by(coach_id=coach.id, role_type=role_type).first()
        if enabled:
            if record:
                record.is_active = True
                if record.granted_by is None:
                    record.granted_by = session_user_id
            else:
                db.session.add(UserRole(
                    coach_id=coach.id,
                    role_type=role_type,
                    granted_by=session_user_id
                ))
        else:
            if record:
                record.is_active = False

    set_role('coordinator', coordinator_selected)
    set_role('admin', admin_selected)

    return True, None


def format_schedule_role(schedule: Schedule) -> str:
    if schedule.is_lead:
        return 'Lead Coach'
    if schedule.is_backup:
        return 'Backup Coach'
    return 'Assistant Coach'


def get_coordinator_coaches() -> list[Coach]:
    return Coach.query.filter(
        Coach.is_active == True,
        or_(
            Coach.role == 'coordinator',
            Coach.roles.any(and_(UserRole.role_type == 'coordinator', UserRole.is_active == True))
        )
    ).all()


def process_coach_unavailability(
    coach: Coach,
    unavailable_date: date,
    unavailable_programs: Optional[Set[str]] = None
) -> tuple[list[NotificationMessage], list[ScheduleChange]]:
    """Handle schedule updates when a coach becomes unavailable."""

    if not unavailable_programs:
        unavailable_programs = {'CNT', 'BAC'}

    day_schedules = Schedule.query.filter(
        Schedule.date == unavailable_date,
        Schedule.status != 'cancelled'
    ).all()

    if not day_schedules:
        return [], []

    # Group schedules by program for the day so we can rebuild the impacted sessions.
    day_assignments: Dict[int, List[Schedule]] = {}
    program_cache: Dict[int, Program] = {}
    for schedule in day_schedules:
        day_assignments.setdefault(schedule.program_id, []).append(schedule)
        if schedule.program_id not in program_cache:
            program_cache[schedule.program_id] = schedule.program

    target_programs: List[Program] = [
        program
        for program in program_cache.values()
        if program.type in unavailable_programs
    ]

    if not target_programs:
        return [], []

    coach_cache: Dict[int, Coach] = {}

    def snapshot(assignments: List[Schedule]) -> Dict[str, dict]:
        role_counts: Dict[str, int] = {}

        def sort_key(item: Schedule):
            primary = 0 if item.is_lead else 2 if item.is_backup else 1
            coach = item.coach or coach_cache.get(item.coach_id)
            if not coach and item.coach_id:
                coach = Coach.query.get(item.coach_id)
                if coach:
                    coach_cache[item.coach_id] = coach
            level = coach.level if coach else -1
            name = coach.name if coach else ''
            return (primary, -level, name)

        snapshot_map: Dict[str, dict] = {}
        for sched in sorted(assignments, key=sort_key):
            role_label = format_schedule_role(sched)
            role_counts[role_label] = role_counts.get(role_label, 0) + 1
            key = role_label if role_counts[role_label] == 1 else f'{role_label} #{role_counts[role_label]}'
            coach = sched.coach or coach_cache.get(sched.coach_id)
            if not coach and sched.coach_id:
                coach = Coach.query.get(sched.coach_id)
                if coach:
                    coach_cache[sched.coach_id] = coach
            snapshot_map[key] = {
                'schedule': sched,
                'role': role_label,
                'coach_id': sched.coach_id,
                'coach_name': coach.name if coach else None,
                'coach_email': coach.email if coach else None
            }

        return snapshot_map

    def notifications_for_change(change: ScheduleChange) -> List[NotificationMessage]:
        messages: List[NotificationMessage] = []
        long_date = unavailable_date.strftime('%A %d %B %Y')
        short_date = unavailable_date.strftime('%d %b %Y')

        if change.status in {'reassigned', 'unfilled'} and change.old_coach_email:
            if change.status == 'reassigned' and change.new_coach_name:
                replacement_line = f'{change.new_coach_name} has been assigned in your place.'
            else:
                replacement_line = 'A replacement has not yet been assigned.'

            messages.append(
                NotificationMessage(
                    recipient=change.old_coach_email,
                    subject=f'Schedule updated for {short_date}',
                    body_text=(
                        f'Hi {change.old_coach_name},\n\n'
                        f'You have been removed as {change.role} for {change.program_type} on {long_date} '
                        f'due to your unavailability.\n'
                        f'{replacement_line}'
                    )
                )
            )

        if change.status in {'reassigned', 'assigned'} and change.new_coach_email:
            messages.append(
                NotificationMessage(
                    recipient=change.new_coach_email,
                    subject=f'New assignment: {change.program_type} on {short_date}',
                    body_text=(
                        f'Hi {change.new_coach_name},\n\n'
                        f'You have been assigned as {change.role} for {change.program_type} on {long_date}.\n'
                        'Please confirm your availability at your earliest convenience.'
                    )
                )
            )

        return messages

    notifications: list[NotificationMessage] = []
    changes: list[ScheduleChange] = []

    last_assignment_map = SchedulingEngine.build_last_assignment_map(unavailable_date)

    type_priority = {'BAC': 0, 'CNT': 1}
    target_programs.sort(key=lambda program: type_priority.get(program.type, 99))

    for program in target_programs:
        existing_assignments = day_assignments.get(program.id, [])
        old_snapshot = snapshot(existing_assignments)

        occupied_ids = {
            sched.coach_id
            for pid, schedules in day_assignments.items()
            if pid != program.id
            for sched in schedules
            if sched.coach_id
        }

        for sched in existing_assignments:
            db.session.delete(sched)
        day_assignments[program.id] = []
        db.session.flush()

        new_assignments = SchedulingEngine.rebalance_program_session(
            unavailable_date,
            program,
            occupied_ids,
            last_assignment_map
        )

        day_assignments[program.id] = new_assignments
        new_snapshot = snapshot(new_assignments)

        keys = set(old_snapshot.keys()) | set(new_snapshot.keys())
        for key in sorted(keys):
            previous = old_snapshot.get(key)
            current = new_snapshot.get(key)

            if previous and current and previous['coach_id'] == current['coach_id']:
                continue

            role_label = (current or previous)['role']

            if previous and current:
                status = 'reassigned'
            elif previous and not current:
                status = 'unfilled'
            else:
                status = 'assigned'

            change = ScheduleChange(
                program_type=program.type,
                program_name=program.type,
                date=unavailable_date,
                role=role_label,
                old_coach_name=previous['coach_name'] if previous else None,
                old_coach_email=previous['coach_email'] if previous else None,
                new_coach_name=current['coach_name'] if current else None,
                new_coach_email=current['coach_email'] if current else None,
                status=status
            )
            changes.append(change)

            if current:
                current['schedule'].status = 'reassigned' if previous else 'scheduled'

            notifications.extend(notifications_for_change(change))

    if not changes:
        return notifications, changes

    summary_lines = []
    for change in changes:
        if change.status == 'reassigned':
            summary_lines.append(
                f'{change.date.strftime("%d %b %Y")} - {change.program_type} ({change.role}): '
                f'{change.old_coach_name or "Unassigned"} -> {change.new_coach_name}'
            )
        elif change.status == 'assigned':
            summary_lines.append(
                f'{change.date.strftime("%d %b %Y")} - {change.program_type} ({change.role}) newly assigned to '
                f'{change.new_coach_name}'
            )
        else:
            summary_lines.append(
                f'{change.date.strftime("%d %b %Y")} - {change.program_type} ({change.role}) still needs a replacement '
                f'(previously {change.old_coach_name}).'
            )

    summary_body = (
        f'The following updates were made after {coach.name} marked unavailable for '
        f'{unavailable_date.strftime("%A %d %B %Y")}:'
        f'\n\n' + '\n'.join(summary_lines)
    )

    for coordinator in get_coordinator_coaches():
        if coordinator.email:
            notifications.append(
                NotificationMessage(
                    recipient=coordinator.email,
                    subject=f'Schedule updates for {unavailable_date.strftime("%d %b %Y")}',
                    body_text=summary_body
                )
            )

    return notifications, changes


def enforce_do_not_schedule(coach: Coach) -> tuple[list[NotificationMessage], list[ScheduleChange]]:
    today = datetime.now().date()

    schedules = Schedule.query.filter(
        Schedule.coach_id == coach.id,
        Schedule.date >= today,
        Schedule.status != 'cancelled'
    ).all()

    if not schedules:
        return [], []

    date_programs: dict[date, Set[str]] = {}
    for schedule in schedules:
        date_programs.setdefault(schedule.date, set()).add(schedule.program.type)

    notifications: list[NotificationMessage] = []
    changes: list[ScheduleChange] = []

    for schedule_date, program_types in sorted(date_programs.items(), key=lambda item: item[0]):
        day_notifications, day_changes = process_coach_unavailability(
            coach,
            schedule_date,
            program_types
        )
        notifications.extend(day_notifications)
        changes.extend(day_changes)

    return notifications, changes

# ==================== HELPER FUNCTIONS ====================

def generate_calendar_weeks(year, month):
    """Return calendar weeks as lists of datetime.date objects."""
    cal = calendar.Calendar(firstweekday=6)  # Sunday-first
    month_iter = list(cal.itermonthdates(year, month))

    weeks = []
    for i in range(0, len(month_iter), 7):
        weeks.append(month_iter[i:i + 7])

    return weeks

# ==================== ROUTES ====================

@app.route('/')
def index():
    """Redirect to login or dashboard based on login status"""
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login page"""
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        coach = Coach.query.filter_by(email=email).first()
        
        if coach and coach.check_password(password):
            session['user_id'] = coach.id
            session['user_name'] = coach.name

            if coach.is_coordinator():
                session['user_role'] = 'coordinator'
            elif coach.has_role('admin'):
                session['user_role'] = 'admin'
            else:
                session['user_role'] = coach.role
            
            flash(f'Welcome back, {coach.name}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password', 'error')

    return render_template('login.html')


@app.route('/apply', methods=['GET', 'POST'])
def apply():
    """Public coach application form"""
    success = False

    if request.method == 'POST':
        form = request.form

        # Required fields that must be provided
        required_fields = {
            'first_name': form.get('first_name', '').strip(),
            'last_name': form.get('last_name', '').strip(),
            'email': form.get('email', '').strip().lower(),
            'archery_experience': form.get('archery_experience', '').strip(),
            'availability_notes': form.get('availability_notes', '').strip(),
            'motivation': form.get('motivation', '').strip()
        }

        missing = [label.replace('_', ' ').title() for label, value in required_fields.items() if not value]
        if missing:
            flash(f"Please complete the required fields: {', '.join(missing)}")
            return render_template('apply.html', success=False)

        email = required_fields['email']

        # Prevent duplicate applications or existing accounts
        existing_coach = Coach.query.filter_by(email=email).first()
        existing_application = CoachApplication.query.filter_by(email=email, status='pending').first()
        if existing_coach:
            flash('An account with this email already exists. Please contact the coaching team for assistance.')
            return render_template('apply.html', success=False)
        if existing_application:
            flash('We already have a pending application for this email. Please wait for a coordinator to review it.')
            return render_template('apply.html', success=False)

        # Optional fields
        phone = form.get('phone', '').strip()
        date_of_birth_raw = form.get('date_of_birth', '').strip()
        coaching_experience = form.get('coaching_experience', '').strip()
        references = form.get('references', '').strip()

        date_of_birth = None
        if date_of_birth_raw:
            try:
                date_of_birth = datetime.strptime(date_of_birth_raw, '%Y-%m-%d').date()
            except ValueError:
                flash('Please provide a valid date of birth in YYYY-MM-DD format.')
                return render_template('apply.html', success=False)

        application = CoachApplication(
            first_name=required_fields['first_name'],
            last_name=required_fields['last_name'],
            email=email,
            phone=phone or None,
            date_of_birth=date_of_birth,
            archery_experience=required_fields['archery_experience'],
            coaching_experience=coaching_experience or None,
            availability_notes=required_fields['availability_notes'],
            motivation=required_fields['motivation'],
            references=references or None
        )

        db.session.add(application)
        db.session.commit()
        success = True

    return render_template('apply.html', success=success)

@app.route('/logout', methods=['POST'])
@login_required
def logout():
    """Logout"""
    session.clear()
    flash('You have been logged out', 'success')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard"""
    current_user = Coach.query.get(session['user_id'])
    
    # Generate greeting
    now = datetime.now()
    hour = now.hour
    
    if 5 <= hour < 12:
        greeting = "Good morning"
    elif 12 <= hour < 17:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"
    
    greeting = f"{greeting}, {current_user.name}."
    
    # Get coordinator insight if applicable
    coordinator_insight = None
    if current_user.role == 'coordinator':
        total_coaches = Coach.query.filter_by(is_active=True).filter(Coach.level != 99).count()
        total_programs = Program.query.filter(Program.status != 'cancelled').count()
        coordinator_insight = f"Managing {total_coaches} active coaches across {total_programs} programs."
    
    # Get statistics
    stats = {
        'coaches': Coach.query.filter_by(is_active=True).filter(Coach.level != 99).count(),
        'programs': Program.query.count(),
        'schedules': Schedule.query.filter(Schedule.date >= datetime.now().date()).count()
    }
    
    # Get upcoming schedules for current user
    upcoming_schedules = Schedule.query.filter(
        Schedule.coach_id == current_user.id,
        Schedule.date >= datetime.now().date(),
        Schedule.is_backup == False
    ).order_by(Schedule.date).limit(10).all()
    
    return render_template('dashboard.html',
                         current_user=current_user,
                         greeting=greeting,
                         coordinator_insight=coordinator_insight,
                         stats=stats,
                         upcoming_schedules=upcoming_schedules)

@app.route('/availability')
@login_required
def availability_page():
    """Availability management page"""
    current_user = Coach.query.get(session['user_id'])

    selected_coach = current_user
    selected_coach_id = request.args.get('coach_id')
    if selected_coach_id and current_user.is_coordinator():
        candidate = Coach.query.get(int(selected_coach_id))
        if candidate and candidate.is_active:
            selected_coach = candidate

    month_offset = int(request.args.get('month_offset', 0))

    today = datetime.now().date()
    current_month = date(today.year, today.month, 1)
    if month_offset != 0:
        month = current_month.month + month_offset
        year = current_month.year
        while month > 12:
            month -= 12
            year += 1
        while month < 1:
            month += 12
            year -= 1
        current_month = date(year, month, 1)

    calendar_weeks = generate_calendar_weeks(current_month.year, current_month.month)

    unavailability_records = CoachAvailability.query.filter(
        CoachAvailability.coach_id == selected_coach.id,
        CoachAvailability.is_available == False,
        CoachAvailability.date >= today
    ).order_by(CoachAvailability.date).all()

    unavailable_dates = {record.date.isoformat() for record in unavailability_records}
    availability_map = {record.date.isoformat(): record for record in unavailability_records}

    coordinators_can_select = current_user.is_coordinator()
    coaches_list = []
    if coordinators_can_select:
        coaches_list = Coach.query.filter_by(is_active=True).order_by(Coach.name).all()

    return render_template(
        'availability.html',
        current_user=current_user,
        selected_coach=selected_coach,
        coaches_list=coaches_list,
        allow_coach_selection=coordinators_can_select,
        current_month=current_month,
        today=today,
        calendar_weeks=calendar_weeks,
        unavailable_dates=unavailable_dates,
        unavailability_records=unavailability_records,
        month_offset=month_offset,
        availability_map=availability_map
    )

@app.route('/availability', methods=['POST'])
@login_required
def add_unavailability():
    """Add unavailability"""
    current_user = Coach.query.get(session['user_id'])
    date_str = request.form.get('date')
    notes = request.form.get('notes', '')
    coach_id_str = request.form.get('coach_id')
    cnt_flag = request.form.get('unavailable_cnt')
    bac_flag = request.form.get('unavailable_bac')

    if not date_str:
        flash('Date is required', 'error')
        return redirect(url_for('availability_page'))

    unavail_date = datetime.strptime(date_str, '%Y-%m-%d').date()

    if unavail_date < datetime.now().date():
        flash('Cannot mark past dates as unavailable', 'error')
        return redirect(url_for('availability_page'))

    cnt_unavailable = bool(cnt_flag)
    bac_unavailable = bool(bac_flag)

    if not cnt_unavailable and not bac_unavailable:
        flash('Select at least one program type to mark as unavailable.', 'error')
        params = {'month_offset': request.args.get('month_offset', 0)}
        if coach_id_str:
            params['coach_id'] = coach_id_str
        return redirect(url_for('availability_page', **params))

    # Check if already exists
    target_coach = current_user
    if coach_id_str and current_user.is_coordinator():
        candidate = Coach.query.get(int(coach_id_str))
        if candidate and candidate.is_active:
            target_coach = candidate

    existing = CoachAvailability.query.filter_by(
        coach_id=target_coach.id,
        date=unavail_date
    ).first()

    if existing:
        availability = existing
        previous_unavailable = set()
        if not availability.available_for_cnt:
            previous_unavailable.add('CNT')
        if not availability.available_for_bac:
            previous_unavailable.add('BAC')
    else:
        availability = CoachAvailability(
            coach_id=target_coach.id,
            date=unavail_date,
            is_available=False,
            notes=notes,
            available_for_cnt=True,
            available_for_bac=True
        )
        db.session.add(availability)
        db.session.flush()
        previous_unavailable = set()

    availability.notes = notes
    availability.available_for_cnt = not cnt_unavailable
    availability.available_for_bac = not bac_unavailable
    availability.is_available = not (cnt_unavailable or bac_unavailable)

    current_unavailable = set()
    if cnt_unavailable:
        current_unavailable.add('CNT')
    if bac_unavailable:
        current_unavailable.add('BAC')

    programs_to_reschedule = (
        current_unavailable - previous_unavailable
        if previous_unavailable else current_unavailable
    )

    notifications: list[NotificationMessage] = []
    changes: list[ScheduleChange] = []
    if programs_to_reschedule:
        notifications, changes = process_coach_unavailability(
            target_coach,
            unavail_date,
            programs_to_reschedule
        )

    db.session.commit()

    if notifications:
        notification_service.send(notifications)

    if programs_to_reschedule:
        if any(change.status == 'unfilled' for change in changes):
            flash('Availability updated. Some sessions still need a replacement. Coordinators have been notified.', 'warning')
        else:
            target_name = target_coach.name if target_coach.id != current_user.id else 'You'
            program_labels = []
            if cnt_unavailable:
                program_labels.append('Come & Try')
            if bac_unavailable:
                program_labels.append('Basic Archery Course')
            program_display = ' and '.join(program_labels) if len(program_labels) == 2 else program_labels[0]
            flash(f'{target_name} marked as unavailable for {program_display} on {unavail_date.strftime("%B %d, %Y")}', 'success')
    else:
        flash('Availability already recorded for the selected programs.', 'info')

    redirect_params = {}
    if coach_id_str and current_user.is_coordinator():
        redirect_params['coach_id'] = target_coach.id
    return redirect(url_for('availability_page', **redirect_params))


@app.route('/schedule-calendar')
@coordinator_required
def schedule_calendar():
    """Coordinator calendar of upcoming schedules"""
    month_offset = int(request.args.get('month_offset', 0))

    today = datetime.now().date()
    current_month = date(today.year, today.month, 1)
    if month_offset != 0:
        month = current_month.month + month_offset
        year = current_month.year
        while month > 12:
            month -= 12
            year += 1
        while month < 1:
            month += 12
            year -= 1
        current_month = date(year, month, 1)

    calendar_weeks = generate_calendar_weeks(current_month.year, current_month.month)

    range_start = calendar_weeks[0][0]
    range_end = calendar_weeks[-1][-1]

    schedules = Schedule.query.join(Coach).join(Program).filter(
        Schedule.date >= range_start,
        Schedule.date <= range_end,
        Schedule.status != 'cancelled'
    ).order_by(Schedule.date.asc(), Schedule.is_lead.desc(), Coach.level.desc()).all()

    calendar_data: dict[str, list[dict[str, str]]] = {}
    for schedule in schedules:
        key = schedule.date.isoformat()
        calendar_data.setdefault(key, []).append({
            'coach': schedule.coach.name,
            'program': schedule.program.type,
            'role': format_schedule_role(schedule)
        })

    return render_template(
        'schedule_calendar.html',
        calendar_weeks=calendar_weeks,
        current_month=current_month,
        today=today,
        calendar_data=calendar_data,
        month_offset=month_offset
    )


@app.route('/admin/tools')
@admin_required
def admin_tools():
    return render_template('admin_tools.html')


@app.route('/admin/tools/purge', methods=['POST'])
@admin_required
def purge_and_regenerate():
    try:
        today = datetime.now().date()

        Schedule.query.filter(Schedule.date >= today).delete()
        Program.query.filter(Program.start_date >= today).delete()
        db.session.commit()

        SchedulingEngine.schedule_three_months()
        db.session.commit()

        flash('Future schedules purged and regenerated successfully.', 'success')
    except Exception as exc:
        db.session.rollback()
        flash(f'Error regenerating schedules: {exc}', 'error')

    return redirect(url_for('admin_tools'))


@app.route('/availability/remove', methods=['POST'])
@login_required
def remove_unavailability():
    """Remove unavailability (mark as available)"""
    current_user = Coach.query.get(session['user_id'])
    date_str = request.form.get('date')
    coach_id_str = request.form.get('coach_id')
    
    if not date_str:
        flash('Date is required', 'error')
        return redirect(url_for('availability_page'))
    
    unavail_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    
    target_coach = current_user
    if coach_id_str and current_user.is_coordinator():
        candidate = Coach.query.get(int(coach_id_str))
        if candidate and candidate.is_active:
            target_coach = candidate

    availability = CoachAvailability.query.filter_by(
        coach_id=target_coach.id,
        date=unavail_date
    ).first()
    
    if availability:
        db.session.delete(availability)
        db.session.commit()
        name_for_flash = target_coach.name if target_coach.id != current_user.id else 'You'
        flash(f'{name_for_flash} marked as available for {unavail_date.strftime("%B %d, %Y")}', 'success')
    else:
        flash('No unavailability found for this date', 'warning')
    
    redirect_params = {}
    if coach_id_str and current_user.is_coordinator():
        redirect_params['coach_id'] = target_coach.id
    return redirect(url_for('availability_page', **redirect_params))

@app.route('/coaches')
@coordinator_required
def coaches_page():
    """Coach management page"""
    coaches = Coach.query.filter_by(is_active=True).order_by(Coach.name).all()
    current_user = Coach.query.get(session['user_id'])
    
    return render_template('coaches.html',
                         current_user=current_user,
                         coaches=coaches)


@app.route('/admin')
@coordinator_required
def admin_portal():
    """Coordinator admin portal"""
    current_user = Coach.query.get(session['user_id'])

    applications = CoachApplication.query.order_by(CoachApplication.submitted_at.desc()).all()
    promotions = CoachPromotion.query.order_by(CoachPromotion.requested_at.desc()).all()
    active_coaches = Coach.query.filter_by(is_active=True).order_by(Coach.name).all()

    stats = {
        'pending_applications': sum(1 for app in applications if app.status == 'pending'),
        'pending_promotions': sum(1 for promo in promotions if promo.status == 'pending'),
        'total_coaches': sum(1 for coach in active_coaches if coach.level != 99),
        'coordinators': sum(1 for coach in active_coaches if coach.is_coordinator())
    }

    return render_template(
        'admin.html',
        current_user=current_user,
        stats=stats,
        applications=applications,
        promotions=promotions,
        coaches=active_coaches
    )


@app.route('/admin/applications/review', methods=['POST'])
@coordinator_required
def review_application():
    """Approve or reject coach applications"""
    data = request.get_json(silent=True) or {}

    application_id = data.get('application_id')
    decision = (data.get('decision') or '').lower()
    notes = (data.get('notes') or '').strip()

    if decision not in {'approved', 'rejected'} or not application_id:
        return jsonify({'error': 'Invalid request'}), 400

    application = CoachApplication.query.get(application_id)
    if not application:
        return jsonify({'error': 'Application not found'}), 404

    if application.status != 'pending':
        return jsonify({'error': 'Application already processed'}), 400

    existing_coach = Coach.query.filter_by(email=application.email).first()
    if decision == 'approved' and existing_coach:
        return jsonify({'error': 'A coach account with this email already exists.'}), 400

    reviewer_id = session.get('user_id')
    application.status = decision
    application.reviewed_at = datetime.utcnow()
    application.reviewed_by = reviewer_id
    application.review_notes = notes or None

    if decision == 'approved':
        new_coach = Coach(
            name=f"{application.first_name} {application.last_name}".strip(),
            email=application.email,
            phone=application.phone,
            level=0,
            is_experienced=False,
            prefer_not_lead=False,
            role='coach',
            is_active=True
        )
        new_coach.set_password('coach123')
        db.session.add(new_coach)

    db.session.commit()

    message = 'Application approved and trainee coach account created.' if decision == 'approved' else 'Application rejected.'
    return jsonify({'status': 'ok', 'message': message})


@app.route('/admin/promotions/request', methods=['POST'])
@coordinator_required
def request_promotion():
    """Submit a promotion request on behalf of a coach"""
    coach_id_raw = request.form.get('coach_id')
    promotion_type = (request.form.get('promotion_type') or '').lower()
    reason = (request.form.get('reason') or '').strip()

    if not coach_id_raw or promotion_type not in {'level', 'experience', 'role'} or not reason:
        flash('Please complete all promotion fields.', 'error')
        return redirect(url_for('admin_portal'))

    try:
        coach_id = int(coach_id_raw)
    except ValueError:
        flash('Invalid coach selection.', 'error')
        return redirect(url_for('admin_portal'))

    coach = Coach.query.get(coach_id)
    if not coach:
        flash('Selected coach was not found.', 'error')
        return redirect(url_for('admin_portal'))

    existing_pending = CoachPromotion.query.filter_by(coach_id=coach_id, status='pending').first()
    if existing_pending:
        flash('There is already a pending promotion request for this coach.', 'warning')
        return redirect(url_for('admin_portal'))

    promotion = CoachPromotion(
        coach_id=coach_id,
        promotion_type=promotion_type,
        reason=reason,
        requested_by=session.get('user_id'),
        from_level=coach.level
    )

    if promotion_type == 'level':
        promotion.to_level = min(3, coach.level + 1)
    else:
        promotion.to_level = coach.level

    db.session.add(promotion)
    db.session.commit()

    flash('Promotion request submitted for review.', 'success')
    return redirect(url_for('admin_portal'))


@app.route('/admin/promotions/decision', methods=['POST'])
@coordinator_required
def approve_promotion():
    """Approve or reject promotion requests"""
    data = request.get_json(silent=True) or {}

    promotion_id = data.get('promotion_id')
    decision = (data.get('decision') or '').lower()

    if decision not in {'approved', 'rejected'} or not promotion_id:
        return jsonify({'error': 'Invalid request'}), 400

    promotion = CoachPromotion.query.get(promotion_id)
    if not promotion:
        return jsonify({'error': 'Promotion request not found'}), 404

    if promotion.status != 'pending':
        return jsonify({'error': 'Promotion request already processed'}), 400

    coach = promotion.coach
    if not coach:
        return jsonify({'error': 'Associated coach not found'}), 404

    promotion.status = decision
    promotion.approved_at = datetime.utcnow()
    promotion.approved_by = session.get('user_id')

    if decision == 'approved':
        if promotion.promotion_type == 'level':
            target_level = promotion.to_level or min(3, coach.level + 1)
            promotion.to_level = target_level
            coach.level = min(99, target_level)
        elif promotion.promotion_type == 'experience':
            coach.is_experienced = True
        elif promotion.promotion_type == 'role':
            if not coach.is_coordinator():
                coach.role = 'coordinator'

            role_record = UserRole.query.filter_by(coach_id=coach.id, role_type='coordinator').first()
            if role_record:
                role_record.is_active = True
            else:
                db.session.add(UserRole(
                    coach_id=coach.id,
                    role_type='coordinator',
                    granted_by=session.get('user_id')
                ))

    db.session.commit()

    message = 'Promotion request approved.' if decision == 'approved' else 'Promotion request rejected.'
    return jsonify({'status': 'ok', 'message': message})


@app.route('/admin/roles/update', methods=['POST'])
@coordinator_required
def update_roles():
    """Update coordinator/admin roles for a coach"""
    coach_id_raw = request.form.get('coach_id')
    if not coach_id_raw:
        return jsonify({'error': 'Coach ID is required'}), 400

    try:
        coach_id = int(coach_id_raw)
    except ValueError:
        return jsonify({'error': 'Invalid coach ID supplied'}), 400

    coach = Coach.query.get(coach_id)
    if not coach:
        return jsonify({'error': 'Coach not found'}), 404

    selected_roles = request.form.getlist('roles')
    valid_roles = {'coordinator', 'admin'}

    invalid_roles = [role for role in selected_roles if role not in valid_roles]
    if invalid_roles:
        return jsonify({'error': f"Unsupported roles: {', '.join(invalid_roles)}"}), 400

    session_user_id = session.get('user_id')

    coordinator_selected = 'coordinator' in selected_roles
    admin_selected = 'admin' in selected_roles

    success, error_message = _apply_role_updates(coach, coordinator_selected, admin_selected, session_user_id)
    if not success:
        return jsonify({'error': error_message}), 400

    db.session.commit()

    updated_roles = coach.get_active_roles()
    if coach.is_coordinator() and 'coordinator' not in updated_roles:
        updated_roles.append('coordinator')

    if coach_id == session_user_id:
        if coach.is_coordinator():
            session['user_role'] = 'coordinator'
        elif coach.has_role('admin'):
            session['user_role'] = 'admin'
        else:
            session['user_role'] = coach.role

    message = f"Roles updated for {coach.name}."
    return jsonify({'status': 'ok', 'message': message, 'roles': updated_roles})


@app.route('/coaches/<int:coach_id>/edit', methods=['GET', 'POST'])
@coordinator_required
def edit_coach(coach_id):
    """Edit an existing coach"""
    coach = Coach.query.get_or_404(coach_id)

    if request.method == 'GET':
        return jsonify({
            'id': coach.id,
            'name': coach.name,
            'email': coach.email,
            'phone': coach.phone,
            'level': coach.level,
            'is_experienced': coach.is_experienced,
            'prefer_not_lead': coach.prefer_not_lead,
            'role': coach.role,
            'is_coordinator': coach.is_coordinator(),
            'is_admin': coach.is_admin(),
            'do_not_schedule': coach.do_not_schedule
        })

    form = request.form

    previous_do_not_schedule = coach.do_not_schedule

    name = (form.get('name') or '').strip()
    email = (form.get('email') or '').strip().lower()
    phone = (form.get('phone') or '').strip() or None
    password = form.get('password', '')
    coordinator_selected = form.get('is_coordinator') is not None
    admin_selected = form.get('is_admin') is not None
    do_not_schedule_selected = form.get('do_not_schedule') is not None

    if not name or not email:
        return jsonify({'error': 'Name and email are required.'}), 400

    level_raw = form.get('level')
    try:
        level = int(level_raw)
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid coach level.'}), 400

    if level not in {0, 1, 2, 3, 99}:
        return jsonify({'error': 'Unsupported coach level.'}), 400

    existing_email = Coach.query.filter(Coach.email == email, Coach.id != coach.id).first()
    if existing_email:
        return jsonify({'error': 'Another coach already uses this email.'}), 400

    coach.name = name
    coach.email = email
    coach.phone = phone
    coach.level = level
    coach.is_experienced = form.get('is_experienced') is not None
    coach.prefer_not_lead = form.get('prefer_not_lead') is not None
    coach.do_not_schedule = do_not_schedule_selected

    if password:
        coach.set_password(password)

    success, error_message = _apply_role_updates(coach, coordinator_selected, admin_selected, session.get('user_id') or coach.id)
    if not success:
        db.session.rollback()
        return jsonify({'error': error_message}), 400

    schedule_notifications: list[NotificationMessage] = []
    if do_not_schedule_selected and not previous_do_not_schedule:
        schedule_notifications, _ = enforce_do_not_schedule(coach)

    db.session.commit()

    if schedule_notifications:
        notification_service.send(schedule_notifications)

    return jsonify({'status': 'ok', 'message': 'Coach updated successfully.'})


@app.route('/coaches/add', methods=['POST'])
@coordinator_required
def add_coach():
    """Add new coach"""
    try:
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        level = int(request.form.get('level'))
        password = request.form.get('password', 'archery123')
        is_experienced = bool(request.form.get('is_experienced'))
        prefer_not_lead = bool(request.form.get('prefer_not_lead'))
        coordinator_selected = request.form.get('is_coordinator') is not None
        admin_selected = request.form.get('is_admin') is not None
        do_not_schedule_selected = request.form.get('do_not_schedule') is not None

        # Check if email already exists
        existing = Coach.query.filter_by(email=email).first()
        if existing and existing.is_active:
            flash('Email already exists', 'error')
            return redirect(url_for('coaches_page'))

        schedule_notifications: list[NotificationMessage] = []
        schedule_changes: list[ScheduleChange] = []

        if existing and not existing.is_active:
            coach = existing
            coach.is_active = True
            coach.name = name
            coach.phone = phone
            coach.level = level
            coach.is_experienced = is_experienced
            coach.prefer_not_lead = prefer_not_lead
            coach.role = 'coordinator' if coordinator_selected else 'coach'
            coach.set_password(password)
            coach.do_not_schedule = do_not_schedule_selected
        else:
            coach = Coach(
                name=name,
                email=email,
                phone=phone,
                level=level,
                is_experienced=is_experienced,
                prefer_not_lead=prefer_not_lead,
                role='coordinator' if coordinator_selected else 'coach',
                do_not_schedule=do_not_schedule_selected
            )
            coach.set_password(password)
            db.session.add(coach)
            db.session.flush()

        success, error_message = _apply_role_updates(
            coach,
            coordinator_selected,
            admin_selected,
            session.get('user_id') or coach.id,
            enforce_minimum=False
        )
        if not success:
            db.session.rollback()
            flash(error_message, 'error')
            return redirect(url_for('coaches_page'))

        if coach.do_not_schedule:
            schedule_notifications, schedule_changes = enforce_do_not_schedule(coach)

        flash(f'Coach {name} added successfully', 'success')

        coordinator_text = 'Yes' if coordinator_selected else 'No'
        admin_text = 'Yes' if admin_selected else 'No'
        schedulable_text = 'No (Do Not Schedule)' if do_not_schedule_selected else 'Yes'

        welcome_message = None
        if email:
            welcome_body = (
                f'Hi {name},\n\n'
                'Welcome to the Frankston Archery Club coaching team!\n\n'
                'Your account has been created with the following details:\n'
                f'  • Login email: {email}\n'
                f'  • Temporary password: {password}\n'
                f'  • Coach level: {level}\n'
                f'  • Coordinator privileges: {coordinator_text}\n'
                f'  • Admin access: {admin_text}\n'
                f'  • Eligible for scheduling: {schedulable_text}\n\n'
                'Please log in as soon as possible to update your password and availability.\n'
                'If anything looks wrong, contact the coaching coordinator.\n\n'
                'Regards,\nFrankston Archery Club'
            )

            welcome_message = NotificationMessage(
                recipient=email,
                subject='Frankston Archery Club Coaching Account Created',
                body_text=welcome_body
            )

        db.session.commit()

        outbound_messages: list[NotificationMessage] = []
        if welcome_message:
            outbound_messages.append(welcome_message)
        outbound_messages.extend(schedule_notifications)

        if outbound_messages:
            notification_service.send(outbound_messages)

    except Exception as e:
        flash(f'Error adding coach: {str(e)}', 'error')

    return redirect(url_for('coaches_page'))

@app.route('/coaches/<int:coach_id>/remove', methods=['POST'])
@coordinator_required
def remove_coach(coach_id):
    """Remove coach"""
    coach = Coach.query.get_or_404(coach_id)
    
    # Don't allow removing yourself
    if coach_id == session['user_id']:
        flash('Cannot remove your own account', 'error')
        return redirect(url_for('coaches_page'))
    
    coach.is_active = False
    db.session.commit()
    
    flash(f'Coach {coach.name} removed successfully', 'success')
    return redirect(url_for('coaches_page'))

@app.route('/generate-schedules')
@coordinator_required
def generate_schedules():
    """Generate schedules for next 3 months"""
    try:
        message = SchedulingEngine.schedule_three_months()
        flash(message, 'success')
    except Exception as e:
        flash(f'Error generating schedules: {str(e)}', 'error')
    
    return redirect(url_for('dashboard'))

# ==================== DATABASE INITIALIZATION ====================

def init_database():
    """Initialize the database with tables and default data"""
    try:
        print("\nInitializing database...")
        
        # Create all tables
        db.create_all()
        print("✓ Database tables created")

        inspector = inspect(db.engine)
        coach_columns = {col['name'] for col in inspector.get_columns('coaches')}
        if 'do_not_schedule' not in coach_columns:
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE coaches ADD COLUMN do_not_schedule BOOLEAN DEFAULT 0'))
            print("✓ Added do_not_schedule column to coaches table")

        availability_columns = {col['name'] for col in inspector.get_columns('coach_availabilities')}
        if 'available_for_cnt' not in availability_columns:
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE coach_availabilities ADD COLUMN available_for_cnt BOOLEAN DEFAULT 1'))
                conn.execute(text('UPDATE coach_availabilities SET available_for_cnt = CASE WHEN is_available = 0 THEN 0 ELSE 1 END'))
            print("✓ Added available_for_cnt column to coach_availabilities")
        if 'available_for_bac' not in availability_columns:
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE coach_availabilities ADD COLUMN available_for_bac BOOLEAN DEFAULT 1'))
                conn.execute(text('UPDATE coach_availabilities SET available_for_bac = CASE WHEN is_available = 0 THEN 0 ELSE 1 END'))
            print("✓ Added available_for_bac column to coach_availabilities")
        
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
    print("FRANKSTON ARCHERY CLUB - DYNAMIC HTML SYSTEM")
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
