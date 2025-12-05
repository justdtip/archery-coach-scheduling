#!/usr/bin/env python3
"""
Database Inspector for Archery Scheduling System
Shows all data in the database
"""

from app import app, db, Coach, Program, Schedule, CoachAvailability
from datetime import datetime
import os

def print_separator():
    print("=" * 60)

with app.app_context():
    # Database file info
    db_path = "instance/archery_scheduling.db"
    if os.path.exists(db_path):
        db_size = os.path.getsize(db_path) / 1024  # Size in KB
        print_separator()
        print(f"📁 Database Location: {os.path.abspath(db_path)}")
        print(f"📊 Database Size: {db_size:.2f} KB")
        print_separator()
    
    # Coaches
    print("\n🏹 COACHES")
    print_separator()
    coaches = Coach.query.all()
    if coaches:
        for c in coaches:
            status = "✓ Active" if c.is_active else "✗ Inactive"
            exp = "⭐ Experienced" if c.is_experienced else "Regular"
            print(f"• {c.name:<20} Level {c.level}  {exp:<15} {status}")
            print(f"  Email: {c.email}")
            if c.phone:
                print(f"  Phone: {c.phone}")
    else:
        print("No coaches registered yet")
    print(f"\nTotal: {len(coaches)} coaches")
    
    # Programs
    print("\n📅 SCHEDULED PROGRAMS")
    print_separator()
    programs = Program.query.order_by(Program.start_date.desc()).all()
    if programs:
        for p in programs:
            schedules = Schedule.query.filter_by(program_id=p.id).all()
            coaches_assigned = Schedule.query.filter_by(
                program_id=p.id, 
                is_backup=False
            ).count()
            backups_assigned = Schedule.query.filter_by(
                program_id=p.id, 
                is_backup=True
            ).count()
            
            print(f"\n{p.type} (ID: {p.id})")
            print(f"  Dates: {p.start_date} to {p.end_date}")
            print(f"  Participants: {p.participant_count}")
            print(f"  Status: {p.status}")
            print(f"  Coaches: {coaches_assigned} regular, {backups_assigned} backup")
            
            # Show assigned coaches
            for s in schedules:
                role = "🌟 Lead" if s.is_lead else ("🔄 Backup" if s.is_backup else "👤 Assistant")
                print(f"    • {s.date}: {s.coach.name} ({role})")
    else:
        print("No programs scheduled yet")
    print(f"\nTotal: {len(programs)} programs")
    
    # Availability
    print("\n📆 AVAILABILITY SETTINGS")
    print_separator()
    avail = CoachAvailability.query.order_by(CoachAvailability.date).all()
    if avail:
        current_date = None
        for a in avail:
            if a.date != current_date:
                current_date = a.date
                print(f"\n{a.date.strftime('%A, %B %d, %Y')}:")
            
            coach_name = Coach.query.get(a.coach_id).name
            cnt_status = "✓" if a.is_available_cnt else "✗"
            bac_status = "✓" if a.is_available_bac else "✗"
            print(f"  • {coach_name:<20} CnT: {cnt_status}  BAC: {bac_status}")
            if a.notes:
                print(f"    Note: {a.notes}")
    else:
        print("No availability settings configured")
    print(f"\nTotal: {len(avail)} availability records")
    
    print("\n" + "=" * 60)
    print("✅ Database inspection complete!")
    print("=" * 60)