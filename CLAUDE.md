# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a scheduling system for the Frankston Archery Club, managing coaches and programs (Come & Try sessions and Basic Archery Courses). The system handles automatic scheduling, availability tracking, and notifications.

## Running the Application

**Primary Application:**
```bash
python app_dynamic.py
```
This runs the main Flask application with Jinja2 templates on port 5000.

**Alternative Versions:**
- `app.py` - Basic API-only version with minimal HTML
- `config.py` - Shared configuration (not standalone)

**Initialize Database:**
The database is created automatically on first run. Default coordinator credentials:
- Email: `admin@frankstonarchery.com`
- Password: `admin123`

**Database Location:**
SQLite database is stored at `instance/archery_scheduling.db` (created automatically).

## Architecture

### Application Structure

**Two Main Applications:**
1. `app_dynamic.py` - Full-featured Flask app with Jinja2 templates (primary)
2. `app.py` - Simplified API-only version (legacy)

Both share the same database models but differ in presentation layer.

### Database Models (`app_dynamic.py` lines 82-275)

**Core Models:**
- `Coach` - Coach information, authentication, and role management
- `Program` - CNT (Come & Try) or BAC (Basic Archery Course) programs
- `Schedule` - Assignment of coaches to programs on specific dates
- `CoachAvailability` - Per-program unavailability tracking

**Management Models:**
- `UserRole` - Additional role assignments (coordinator, admin)
- `CoachApplication` - Public applications from prospective coaches
- `CoachPromotion` - Track level promotions and role changes
- `ScheduleOverride` - Historical record of schedule changes

**Key Relationships:**
- Programs have many Schedules (one per session date)
- Schedules link Coach + Program + Date
- Each schedule has `is_lead` and `is_backup` flags

### Scheduling Engine (`app_dynamic.py` lines 277-813)

The `SchedulingEngine` class contains the core scheduling logic:

**Key Algorithms:**
1. `schedule_three_months()` - Generates 13 weeks of schedules
   - CNT every Saturday
   - BAC rotations starting first Saturday of each month (3-week courses)
   - Schedules BAC before CNT on days with both programs

2. `schedule_program()` - Assigns coaches to a specific program
   - Enforces coach level requirements (CNT needs Level 1+, BAC Lead needs Level 2+)
   - Implements fairness: prevents consecutive assignments (except BAC leads)
   - Assigns: Lead → Assistants → Backup (one backup per program)

3. `rebalance_program_session()` - Rebuilds assignments for a single session
   - Used when coach availability changes
   - Respects already-occupied coaches from other programs on same day

4. `find_replacement()` - Finds substitute coach for a schedule
   - Considers role requirements (lead vs assistant)
   - Excludes already-scheduled coaches

**Coach Availability:**
- `CoachAvailability` supports per-program unavailability via `available_for_cnt` and `available_for_bac` flags
- Backwards compatible with legacy `is_available` boolean
- Setting unavailability triggers automatic rescheduling via `process_coach_unavailability()`

**Fairness Rules:**
- Tracks last assignment date per coach
- Prevents assignments within 7 days (except BAC leads can have consecutive weeks)
- Prefers coaches who haven't worked recently

### Authentication & Authorization (`app_dynamic.py` lines 814-869)

**Decorators:**
- `@login_required` - Requires authenticated session
- `@coordinator_required` - Requires coordinator or admin role
- `@admin_required` - Requires admin role

**Role System:**
- Coach has base `role` field ('coach' or 'coordinator')
- Additional roles tracked in `UserRole` table
- `Coach.is_coordinator()` and `Coach.has_role()` methods check privileges
- Level 99 coaches are admins never scheduled for programs

**Role Management:**
- `_apply_role_updates()` helper enforces role constraints
- Ensures at least one coordinator remains active
- Updates both legacy `role` field and `UserRole` records

### Notification System (`notification_service.py`)

**Purpose:**
Sends notifications when schedules change (reassignments, new assignments, unfilled positions).

**Architecture:**
- `NotificationMessage` dataclass: recipient, subject, body_text, optional body_html
- `NotificationService` class with pluggable providers
- Default provider: logs to stdout
- Optional provider: AWS SES (requires env vars)

**Configuration (environment variables):**
- `EMAIL_PROVIDER` - 'log' (default) or 'ses'
- `SES_REGION` - AWS region (default: 'ap-southeast-2')
- `SES_FROM_EMAIL` - Required for SES provider

**Usage Pattern:**
```python
notifications, changes = process_coach_unavailability(coach, date, programs)
notification_service.send(notifications)
```

### Schedule Change Tracking

**Process Flow:**
1. Coach marks unavailable for a date/program
2. `process_coach_unavailability()` rebuilds affected sessions
3. Returns `(notifications, changes)` tuple
4. `ScheduleChange` dataclass tracks old→new assignments
5. Notifications sent to affected coaches and coordinators

**Implementation (`app_dynamic.py` lines 940-1158):**
- Takes snapshot of assignments before/after changes
- Detects: reassigned, assigned (new), unfilled (no replacement)
- Generates personalized notifications per coach
- Sends summary to all coordinators

**"Do Not Schedule" Feature:**
- `Coach.do_not_schedule` flag removes coach from all future schedules
- `enforce_do_not_schedule()` processes all future assignments
- Used for long-term unavailability (sabbatical, injury, etc.)

## Key Routes & Features

### Public Routes
- `GET /` - Redirects to login or dashboard
- `GET /login`, `POST /login` - Authentication
- `GET /apply`, `POST /apply` - Public coach application form

### Coach Routes
- `GET /dashboard` - Coach dashboard with upcoming assignments
- `GET /availability` - Calendar view to mark unavailability
- `POST /availability` - Mark dates/programs as unavailable
- `POST /availability/remove` - Remove unavailability

### Coordinator Routes
- `GET /admin` - Admin portal with applications, promotions, coaches
- `GET /schedule-calendar` - Monthly calendar view of all schedules
- `GET /coaches` - Coach management
- `POST /coaches/add` - Add new coach
- `GET/POST /coaches/<id>/edit` - Edit coach details
- `POST /coaches/<id>/remove` - Deactivate coach
- `POST /admin/applications/review` - Approve/reject applications
- `POST /admin/promotions/request` - Submit promotion request
- `POST /admin/promotions/decision` - Approve/reject promotion
- `POST /admin/roles/update` - Update coordinator/admin roles

### Admin Routes
- `GET /admin/tools` - Administrative tools
- `POST /admin/tools/purge` - Purge and regenerate all future schedules

## Database Schema Notes

**Coach Levels:**
- 0: Trainee (can assist only)
- 1: Level 1 coach (can run CNT, experienced can lead)
- 2: Level 2 coach (can lead BAC)
- 3: Level 3 coach (can lead any program)
- 99: Non-coach admin (never scheduled)

**Coach Flags:**
- `is_experienced`: Level 1 coaches with experience can lead CNT
- `prefer_not_lead`: Avoid assigning as lead coach
- `do_not_schedule`: Exclude from all future schedules
- `is_active`: Soft delete flag

**Schedule Constraints:**
- `unique_coach_date_program` - One assignment per coach per program per date
- Coach can be assigned to both CNT and BAC on same day (different programs)

## Template System

Templates use Jinja2 and are located in `templates/`:
- `base.html` - Base layout with navigation
- `login.html`, `apply.html` - Public pages
- `dashboard.html` - Coach dashboard
- `availability.html` - Availability calendar
- `coaches.html` - Coach list (coordinator)
- `admin.html` - Admin portal (coordinator)
- `schedule_calendar.html` - Schedule calendar (coordinator)
- `admin_tools.html` - Admin utilities

## Important Implementation Details

**Database Migrations:**
The app uses runtime schema checks and ALTER TABLE statements (lines 2119-2136) to add new columns to existing databases. This avoids the need for migration tools but requires careful ordering.

**Session Management:**
Flask sessions store `user_id`, `user_role`, and `user_name`. The `user_role` is dynamically updated when roles change.

**Calendar Generation:**
`generate_calendar_weeks()` helper creates Sunday-first calendar grids for month views.

**Date Handling:**
- All programs run on Saturdays
- BAC courses are 3 consecutive Saturdays
- CNT sessions are single-day events
- "Next 3 months" means 13 weeks of Saturdays

**Environment Variables:**
- `SECRET_KEY` - Flask secret (defaults to dev key)
- `EMAIL_PROVIDER`, `SES_REGION`, `SES_FROM_EMAIL` - Email configuration

**Password Hashing:**
Uses SHA256 (not bcrypt). Simple implementation suitable for internal club use but not cryptographically robust for production.

## Testing & Development

No test suite currently exists. Manual testing workflow:
1. Start app: `python app_dynamic.py`
2. Login with admin@frankstonarchery.com / admin123
3. Add coaches via `/coaches`
4. Generate schedules via dashboard or `/generate-schedules`
5. Test availability marking and automatic rescheduling
6. Check notification logs in console

**Sample Data:**
`init_sample_data.py` can populate test coaches (requires app running).
