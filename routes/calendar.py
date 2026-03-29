from flask import Blueprint, render_template, jsonify
from models import get_db

calendar_bp = Blueprint('calendar', __name__)

STATUS_COLORS = {
    'pending':     '#f59e0b',
    'scheduled':   '#3b82f6',
    'in_progress': '#8b5cf6',
    'complete':    '#10b981',
    'invoiced':    '#6b7280',
}


@calendar_bp.route('/calendar')
def index():
    return render_template('calendar/index.html')


@calendar_bp.route('/calendar/events')
def events():
    with get_db() as conn:
        jobs = conn.execute("""
            SELECT j.id, j.reference, j.customer_name,
                   j.scheduled_date, j.scheduled_time,
                   j.status, j.address, j.suburb, r.name as region_name
            FROM jobs j JOIN regions r ON j.region_id = r.id
            WHERE j.scheduled_date IS NOT NULL
            AND j.job_type = 'booking'
        """).fetchall()

    result = []
    for job in jobs:
        # Build ISO 8601 start — include time if set, date-only otherwise
        if job['scheduled_time']:
            start = f"{job['scheduled_date']}T{job['scheduled_time']}:00"
            all_day = False
        else:
            start = job['scheduled_date']
            all_day = True

        location = job['address'] or job['suburb'] or ''
        result.append({
            'id':      job['id'],
            'title':   f"{job['reference']} — {job['customer_name']}",
            'start':   start,
            'allDay':  all_day,
            'color':   STATUS_COLORS.get(job['status'], '#3b82f6'),
            'url':     f"/jobs/{job['id']}",
            'extendedProps': {
                'region':  job['region_name'],
                'status':  job['status'],
                'address': location,
                'time':    job['scheduled_time'] or '',
            }
        })
    return jsonify(result)
