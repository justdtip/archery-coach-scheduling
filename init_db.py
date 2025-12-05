#!/usr/bin/env python3
"""
Initialize the database with sample coaches for testing.
Run this after starting the Flask app at least once.
"""

import requests
import json
from datetime import datetime, timedelta

# Configuration
BASE_URL = "http://localhost:5000/api"

def init_database():
    """Initialize database tables."""
    response = requests.post(f"{BASE_URL}/init")
    print(f"Database initialization: {response.json()}")

def add_sample_coaches():
    """Add sample coaches to the database."""
    coaches = [
        # Level 2 coaches
        {"name": "Sarah Johnson", "email": "sarah@archeryclub.com", "level": 2, "is_experienced": True},
        {"name": "Michael Chen", "email": "michael@archeryclub.com", "level": 2, "is_experienced": True},
        {"name": "Emma Wilson", "email": "emma@archeryclub.com", "level": 2, "is_experienced": True},
        
        # Experienced Level 1 coaches
        {"name": "James Brown", "email": "james@archeryclub.com", "level": 1, "is_experienced": True},
        {"name": "Lisa Garcia", "email": "lisa@archeryclub.com", "level": 1, "is_experienced": True},
        {"name": "David Martinez", "email": "david@archeryclub.com", "level": 1, "is_experienced": True},
        
        # Regular Level 1 coaches
        {"name": "Amy Thompson", "email": "amy@archeryclub.com", "level": 1, "is_experienced": False},
        {"name": "Robert Lee", "email": "robert@archeryclub.com", "level": 1, "is_experienced": False},
        {"name": "Jennifer White", "email": "jennifer@archeryclub.com", "level": 1, "is_experienced": False},
        {"name": "Christopher Moore", "email": "chris@archeryclub.com", "level": 1, "is_experienced": False},
    ]
    
    for coach in coaches:
        response = requests.post(
            f"{BASE_URL}/coaches",
            json=coach,
            headers={"Content-Type": "application/json"}
        )
        if response.status_code == 201:
            print(f"Added coach: {coach['name']} (Level {coach['level']})")
        else:
            print(f"Failed to add coach: {coach['name']}")

def create_sample_schedule():
    """Create a sample schedule for testing."""
    # Get next Saturday
    today = datetime.now()
    days_until_saturday = (5 - today.weekday()) % 7
    if days_until_saturday == 0:
        days_until_saturday = 7
    next_saturday = today + timedelta(days=days_until_saturday)
    
    # Schedule a CnT session
    cnt_schedule = {
        "program_type": "CNT",
        "start_date": next_saturday.strftime("%Y-%m-%d"),
        "participant_count": 10
    }
    
    response = requests.post(
        f"{BASE_URL}/schedule",
        json=cnt_schedule,
        headers={"Content-Type": "application/json"}
    )
    
    if response.status_code == 201:
        print(f"\nCreated CnT schedule for {cnt_schedule['start_date']}:")
        data = response.json()
        for schedule in data['schedules']:
            role = "Lead" if schedule['is_lead'] else ("Backup" if schedule['is_backup'] else "Assistant")
            print(f"  - {schedule['coach_name']} ({role})")
    
    # Schedule a BAC course (3 consecutive Saturdays)
    bac_schedule = {
        "program_type": "BAC",
        "start_date": next_saturday.strftime("%Y-%m-%d"),
        "participant_count": 10
    }
    
    response = requests.post(
        f"{BASE_URL}/schedule",
        json=bac_schedule,
        headers={"Content-Type": "application/json"}
    )
    
    if response.status_code == 201:
        print(f"\nCreated BAC schedule starting {bac_schedule['start_date']} (3 weeks):")
        data = response.json()
        current_date = None
        for schedule in data['schedules']:
            if schedule['date'] != current_date:
                current_date = schedule['date']
                print(f"\n  Week of {current_date}:")
            role = "Lead" if schedule['is_lead'] else ("Backup" if schedule['is_backup'] else "Assistant")
            print(f"    - {schedule['coach_name']} ({role})")

def main():
    print("Archery Club Scheduling System - Database Setup")
    print("=" * 50)
    
    try:
        # Initialize database
        print("\n1. Initializing database...")
        init_database()
        
        # Add sample coaches
        print("\n2. Adding sample coaches...")
        add_sample_coaches()
        
        # Create sample schedule
        print("\n3. Creating sample schedule...")
        create_sample_schedule()
        
        print("\n" + "=" * 50)
        print("Setup complete! The system is ready to use.")
        print("\nYou can now:")
        print("  - View all programs at: GET /api/programs")
        print("  - View all coaches at: GET /api/coaches")
        print("  - Create new schedules at: POST /api/schedule")
        print("  - Override schedules at: POST /api/schedule/{id}/override")
        
    except requests.exceptions.ConnectionError:
        print("\nError: Could not connect to the Flask server.")
        print("Make sure the Flask app is running (python app.py)")
    except Exception as e:
        print(f"\nError: {e}")

if __name__ == "__main__":
    main()