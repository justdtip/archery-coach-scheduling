#!/usr/bin/env python3
"""
Initialize the database with sample coaches and data for testing.
Run this script to add test data to the dynamic HTML application.
"""

import sys
import os

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app_dynamic import app, db, Coach, SchedulingEngine
from datetime import datetime, timedelta

def add_sample_coaches():
    """Add sample coaches to the database."""
    
    sample_coaches = [
        # Level 3 coaches (can lead everything)
        {"name": "Sarah Johnson", "email": "sarah@frankstonarchery.com", "level": 3, "is_experienced": True, "phone": "0412345678"},
        {"name": "Michael Chen", "email": "michael@frankstonarchery.com", "level": 3, "is_experienced": True, "phone": "0423456789"},
        
        # Level 2 coaches (can lead BAC)
        {"name": "Emma Wilson", "email": "emma@frankstonarchery.com", "level": 2, "is_experienced": True, "phone": "0434567890"},
        {"name": "Robert Taylor", "email": "robert@frankstonarchery.com", "level": 2, "is_experienced": True, "phone": "0445678901"},
        {"name": "Lisa Brown", "email": "lisa@frankstonarchery.com", "level": 2, "is_experienced": True, "phone": "0456789012"},
        
        # Experienced Level 1 coaches (can lead CNT)
        {"name": "James Davis", "email": "james@frankstonarchery.com", "level": 1, "is_experienced": True, "phone": "0467890123"},
        {"name": "Jessica Miller", "email": "jessica@frankstonarchery.com", "level": 1, "is_experienced": True, "phone": "0478901234"},
        {"name": "David Anderson", "email": "david@frankstonarchery.com", "level": 1, "is_experienced": True, "phone": "0489012345"},
        
        # Regular Level 1 coaches
        {"name": "Amy Thompson", "email": "amy@frankstonarchery.com", "level": 1, "is_experienced": False, "phone": "0490123456"},
        {"name": "Christopher Moore", "email": "chris@frankstonarchery.com", "level": 1, "is_experienced": False, "phone": "0401234567"},
        {"name": "Jennifer White", "email": "jennifer@frankstonarchery.com", "level": 1, "is_experienced": False, "phone": "0412345670"},
        
        # Trainees
        {"name": "Daniel Garcia", "email": "daniel@frankstonarchery.com", "level": 0, "is_experienced": False, "phone": "0423456781"},
        {"name": "Michelle Lee", "email": "michelle@frankstonarchery.com", "level": 0, "is_experienced": False, "phone": "0434567892"},
    ]
    
    added_count = 0
    
    for coach_data in sample_coaches:
        # Check if coach already exists
        existing = Coach.query.filter_by(email=coach_data['email']).first()
        if existing:
            print(f"Coach {coach_data['name']} already exists, skipping...")
            continue
        
        coach = Coach(
            name=coach_data['name'],
            email=coach_data['email'],
            phone=coach_data.get('phone'),
            level=coach_data['level'],
            is_experienced=coach_data['is_experienced'],
            is_active=True,
            role='coach'
        )
        coach.set_password('coach123')  # Default password for all test coaches
        
        db.session.add(coach)
        added_count += 1
        print(f"Added coach: {coach_data['name']} (Level {coach_data['level']}, Email: {coach_data['email']})")
    
    db.session.commit()
    return added_count

def generate_initial_schedules():
    """Generate schedules for the next month."""
    try:
        message = SchedulingEngine.schedule_three_months()
        print(f"✓ {message}")
        return True
    except Exception as e:
        print(f"✗ Error generating schedules: {e}")
        return False

def main():
    print("Frankston Archery Club - Sample Data Initialization")
    print("=" * 55)
    
    with app.app_context():
        try:
            print("\n1. Adding sample coaches...")
            added_count = add_sample_coaches()
            print(f"✓ Added {added_count} new coaches to the database")
            
            print("\n2. Generating initial schedules...")
            if generate_initial_schedules():
                print("✓ Initial schedules generated successfully")
            else:
                print("⚠️  Schedule generation completed with warnings")
            
            # Display summary
            total_coaches = Coach.query.filter_by(is_active=True).filter(Coach.level != 99).count()
            print(f"\n✅ Database initialization complete!")
            print(f"   Total active coaches: {total_coaches}")
            print(f"   Default password for test coaches: 'coach123'")
            print(f"   Admin login: admin@frankstonarchery.com / admin123")
            
            print(f"\n🚀 You can now test the system at: http://localhost:5000")
            
        except Exception as e:
            print(f"\n❌ Error during initialization: {e}")
            return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())