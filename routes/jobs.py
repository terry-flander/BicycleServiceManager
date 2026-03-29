from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import get_db
from datetime import date

jobs_bp = Blueprint('jobs', __name__)

TIME_SLOTS = [
    '09:00', '10:00', '11:00', '12:00',
    '13:00', '14:00', '15:00', '16:00', '17:00',
]

TIME_LABELS = {
    '09:00': '9:00 AM',  '10:00': '10:00 AM', '11:00': '11:00 AM',
    '12:00': '12:00 PM', '13:00': '1:00 PM',  '14:00': '2:00 PM',
    '15:00': '3:00 PM',  '16:00': '4:00 PM',  '17:00': '5:00 PM',
}

JOB_TYPES = {
    'booking':  {'label': 'Booking',  'prefix': 'FB'},
    'workshop': {'label': 'Workshop', 'prefix': 'PB'},
}


def generate_reference(job_type):
    """Independent sequence per job_type: FB- for bookings, PB- for workshop.
    Uses MAX on the numeric suffix so deletions never cause collisions.
    """
    prefix = JOB_TYPES[job_type]['prefix']
    with get_db() as conn:
        row = conn.execute(
            "SELECT MAX(CAST(SUBSTR(reference, ?) AS INTEGER)) as max_n "
            "FROM jobs WHERE job_type=?",
            (len(prefix) + 2, job_type)).fetchone()
        next_id = (row['max_n'] or 0) + 1
    return f'{prefix}-{next_id:04d}'


def upsert_customer(conn, name, email, phone, suburb, address=''):
    """
    Find or create a customer by email.
    Returns (customer_id, customer_address).
    """
    email = (email or '').strip().lower()
    name  = (name  or '').strip()
    if not email:
        existing = conn.execute(
            "SELECT id, address FROM customers WHERE name=?", (name,)).fetchone()
        if existing:
            return existing['id'], existing['address'] or ''
        email = f"unknown_{name.lower().replace(' ','_')}@unknown.local"

    existing = conn.execute(
        "SELECT id, address FROM customers WHERE email=?", (email,)).fetchone()
    if existing:
        new_address = (address or '').strip() or existing['address'] or ''
        conn.execute("""
            UPDATE customers SET name=?, phone=?, suburb=?, address=? WHERE id=?
        """, (name, (phone or '').strip(), (suburb or '').strip(),
              new_address, existing['id']))
        return existing['id'], new_address
    else:
        conn.execute("""
            INSERT INTO customers (email, name, phone, suburb, address)
            VALUES (?, ?, ?, ?, ?)
        """, (email, name, (phone or '').strip(),
              (suburb or '').strip(), (address or '').strip()))
        return conn.execute(
            "SELECT id FROM customers WHERE email=?", (email,)).fetchone()['id'], \
               (address or '').strip()


@jobs_bp.route('/')
def index():
    status    = request.args.get('status', '')
    region_id = request.args.get('region_id', '')
    job_type  = request.args.get('job_type', '')
    with get_db() as conn:
        query = """
            SELECT j.*, r.name as region_name,
                   COALESCE((SELECT SUM(quantity*unit_cost)
                             FROM job_parts WHERE job_id=j.id), 0) as total,
                   c.id as cust_id
            FROM jobs j
            JOIN regions r ON j.region_id = r.id
            LEFT JOIN customers c ON j.customer_id = c.id
            WHERE 1=1
        """
        params = []
        if status:
            query += " AND j.status = ?"
            params.append(status)
        if region_id:
            query += " AND j.region_id = ?"
            params.append(int(region_id))
        if job_type:
            query += " AND j.job_type = ?"
            params.append(job_type)
        query += " ORDER BY j.scheduled_date ASC, j.scheduled_time ASC, j.id DESC"
        jobs    = conn.execute(query, params).fetchall()
        regions = conn.execute("SELECT * FROM regions ORDER BY name").fetchall()
    return render_template('jobs/index.html', jobs=jobs, regions=regions,
                           status=status, region_id=region_id, job_type=job_type,
                           TIME_LABELS=TIME_LABELS, JOB_TYPES=JOB_TYPES)


@jobs_bp.route('/jobs/new', methods=['GET', 'POST'])
def new_job():
    with get_db() as conn:
        regions = conn.execute("SELECT * FROM regions ORDER BY name").fetchall()
    if request.method == 'POST':
        region_id  = int(request.form['region_id'])
        suburb     = request.form.get('suburb', '').strip()
        job_type   = request.form.get('job_type', 'booking')
        sched_date = request.form.get('scheduled_date') or None
        # Workshop jobs have no time slot
        sched_time = request.form.get('scheduled_time') or None
        if job_type == 'workshop':
            sched_time = None
        ref        = generate_reference(job_type)
        cust_name  = request.form['customer_name']
        cust_email = request.form.get('customer_email', '').strip()
        cust_phone = request.form.get('customer_phone', '').strip()

        cust_address = request.form.get('customer_address', '').strip()
        with get_db() as conn:
            customer_id, stored_address = upsert_customer(
                conn, cust_name, cust_email, cust_phone, suburb, cust_address)
            explicit_address = request.form.get('address', '').strip()
            job_address = explicit_address or stored_address or suburb
            conn.execute("""
                INSERT INTO jobs (reference, job_type, customer_id, customer_name,
                    customer_email, customer_phone, suburb, address, description,
                    region_id, tax_inclusive, scheduled_date, scheduled_time,
                    status, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """, (ref, job_type, customer_id, cust_name, cust_email, cust_phone,
                  suburb, job_address, request.form.get('description', ''),
                  region_id,
                  1 if request.form.get('tax_inclusive', '1') == '1' else 0,
                  sched_date, sched_time,
                  request.form.get('notes', '')))
            job_id = conn.execute(
                "SELECT id FROM jobs WHERE reference=?", (ref,)).fetchone()['id']
            conn.commit()

        msg = f'{JOB_TYPES[job_type]["label"]} {ref} created'
        if sched_date:
            msg += f', scheduled for {sched_date}'
            if sched_time:
                msg += f' at {TIME_LABELS.get(sched_time, sched_time)}'
        flash(msg + '.', 'success')
        return redirect(url_for('jobs.job_detail', job_id=job_id))

    with get_db() as conn:
        suburbs_list = conn.execute("""
            SELECT s.name, s.region_id, r.name as region_name
            FROM suburbs s JOIN regions r ON s.region_id=r.id
            ORDER BY s.name
        """).fetchall()
    return render_template('jobs/new.html', regions=regions,
                           TIME_SLOTS=TIME_SLOTS, TIME_LABELS=TIME_LABELS,
                           JOB_TYPES=JOB_TYPES, suburbs_list=suburbs_list,
                           today=date.today().isoformat())


@jobs_bp.route('/jobs/<int:job_id>')
def job_detail(job_id):
    with get_db() as conn:
        job = conn.execute("""
            SELECT j.*, r.name as region_name, r.visit_day,
                   c.id as cust_id
            FROM jobs j
            JOIN regions r ON j.region_id=r.id
            LEFT JOIN customers c ON j.customer_id=c.id
            WHERE j.id=?
        """, (job_id,)).fetchone()
        if not job:
            return "Job not found", 404
        job_parts = conn.execute(
            "SELECT * FROM job_parts WHERE job_id=? ORDER BY id",
            (job_id,)).fetchall()
        parts = conn.execute(
            "SELECT * FROM parts WHERE active=1 ORDER BY name").fetchall()
    total = sum(jp['quantity'] * jp['unit_cost'] for jp in job_parts)
    return render_template('jobs/detail.html', job=job, job_parts=job_parts,
                           parts=parts, total=total, TIME_LABELS=TIME_LABELS,
                           JOB_TYPES=JOB_TYPES)


@jobs_bp.route('/jobs/<int:job_id>/edit', methods=['GET', 'POST'])
def edit_job(job_id):
    with get_db() as conn:
        job     = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        regions = conn.execute("SELECT * FROM regions ORDER BY name").fetchall()
    if not job:
        return "Job not found", 404
    if request.method == 'POST':
        suburb     = request.form.get('suburb', '').strip()
        address    = request.form.get('address', '').strip() or suburb
        cust_name  = request.form['customer_name']
        cust_email = request.form.get('customer_email', '').strip()
        cust_phone = request.form.get('customer_phone', '').strip()
        job_type   = request.form.get('job_type', job['job_type'])
        sched_time = request.form.get('scheduled_time') or None
        if job_type == 'workshop':
            sched_time = None
        cust_address = request.form.get('customer_address', '').strip()
        with get_db() as conn:
            customer_id, _ = upsert_customer(
                conn, cust_name, cust_email, cust_phone, suburb, cust_address)
            conn.execute("""
                UPDATE jobs SET job_type=?, customer_id=?, customer_name=?,
                    customer_email=?, customer_phone=?, suburb=?, address=?,
                    description=?, region_id=?, tax_inclusive=?,
                    scheduled_date=?, scheduled_time=?, status=?, notes=?
                WHERE id=?
            """, (job_type, customer_id, cust_name, cust_email, cust_phone,
                  suburb, address, request.form.get('description', ''),
                  int(request.form['region_id']),
                  1 if request.form.get('tax_inclusive', '1') == '1' else 0,
                  request.form.get('scheduled_date') or None,
                  sched_time,
                  request.form['status'],
                  request.form.get('notes', ''),
                  job_id))
            conn.commit()
        flash('Job updated.', 'success')
        return redirect(url_for('jobs.job_detail', job_id=job_id))
    with get_db() as conn:
        suburbs_list = conn.execute("""
            SELECT s.name, s.region_id, r.name as region_name
            FROM suburbs s JOIN regions r ON s.region_id=r.id
            ORDER BY s.name
        """).fetchall()
    return render_template('jobs/edit.html', job=job, regions=regions,
                           TIME_SLOTS=TIME_SLOTS, TIME_LABELS=TIME_LABELS,
                           JOB_TYPES=JOB_TYPES, suburbs_list=suburbs_list)


@jobs_bp.route('/jobs/<int:job_id>/add-part', methods=['POST'])
def add_part(job_id):
    part_id = request.form.get('part_id')
    if part_id and part_id.strip():
        with get_db() as conn:
            part = conn.execute(
                "SELECT * FROM parts WHERE id=?", (int(part_id),)).fetchone()
            conn.execute("""
                INSERT INTO job_parts (job_id, part_id, description, part_number, quantity, unit_cost)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (job_id, part['id'], part['name'], part['part_number'],
                  float(request.form.get('quantity', 1)), part['unit_cost']))
            status = conn.execute(
                "SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()['status']
            if status in ('pending', 'scheduled'):
                conn.execute(
                    "UPDATE jobs SET status='in_progress' WHERE id=?", (job_id,))
            conn.commit()
    else:
        with get_db() as conn:
            conn.execute("""
                INSERT INTO job_parts (job_id, description, part_number, quantity, unit_cost)
                VALUES (?, ?, ?, ?, ?)
            """, (job_id, request.form['description'],
                  request.form.get('part_number', ''),
                  float(request.form.get('quantity', 1)),
                  float(request.form.get('unit_cost', 0))))
            status = conn.execute(
                "SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()['status']
            if status in ('pending', 'scheduled'):
                conn.execute(
                    "UPDATE jobs SET status='in_progress' WHERE id=?", (job_id,))
            conn.commit()
    flash('Part added.', 'success')
    return redirect(url_for('jobs.job_detail', job_id=job_id))


@jobs_bp.route('/jobs/<int:job_id>/remove-part/<int:jp_id>', methods=['POST'])
def remove_part(job_id, jp_id):
    with get_db() as conn:
        conn.execute(
            "DELETE FROM job_parts WHERE id=? AND job_id=?", (jp_id, job_id))
        conn.commit()
    flash('Part removed.', 'success')
    return redirect(url_for('jobs.job_detail', job_id=job_id))


@jobs_bp.route('/jobs/<int:job_id>/delete', methods=['POST'])
def delete_job(job_id):
    with get_db() as conn:
        job = conn.execute(
            "SELECT reference FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            return "Job not found", 404
        conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        conn.commit()
    flash(f'Job {job["reference"]} deleted.', 'success')
    return redirect(url_for('jobs.index'))


@jobs_bp.route('/jobs/<int:job_id>/status', methods=['POST'])
def update_status(job_id):
    new_status = request.form['status']
    with get_db() as conn:
        conn.execute(
            "UPDATE jobs SET status=? WHERE id=?", (new_status, job_id))
        conn.commit()
    flash(f'Status updated to {new_status}.', 'success')
    return redirect(url_for('jobs.job_detail', job_id=job_id))
