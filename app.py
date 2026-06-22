from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, make_response, send_from_directory
import mysql.connector
import bcrypt
import io  # For generating .txt files
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'nwel@prac'  # Change this for security
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'static', 'uploads')
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}

# Scoring scale: internal scores are on a 0..INTERNAL_MAX scale.
# DISPLAY_MAX is the visible input max for all criteria (consistent scale).
INTERNAL_MAX = 10.0
DISPLAY_MAX = INTERNAL_MAX

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',  # Default XAMPP user
        password='',  # Default XAMPP password (empty)
        database='tab_sql',
        buffered=True
    )

# Helper: Hash password
def hash_password(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

# Helper: Check password
def check_password(hashed, password):
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

# Helper: Get current user
def get_current_user():
    if 'user_id' in session:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE id = %s", (session['user_id'],))
        user = cursor.fetchone()
        conn.close()
        return user
    return None

# Helper: Check allowed file extensions
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# Helper: Calculate individual judge's total score for a contestant
def calculate_judge_score(judge_id, contestant_id, event_id):
    """
    Calculate a specific judge's total score for a contestant.
    Returns the sum of all scores given by the judge to this contestant.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT SUM(v.score) as total
        FROM votes v
        WHERE v.judge_id = %s AND v.contestant_id = %s AND v.event_id = %s
    """, (judge_id, contestant_id, event_id))
    result = cursor.fetchone()
    conn.close()
    return float(result['total']) if result and result['total'] else 0.0

# Helper: Get all judge scores for a contestant
def get_all_judge_scores(contestant_id, event_id):
    """
    Retrieve all individual judge scores for a contestant.
    Returns a dict: {judge_id: {judge_name, total_score}}
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT DISTINCT v.judge_id, u.name
        FROM votes v
        JOIN users u ON v.judge_id = u.id
        WHERE v.contestant_id = %s AND v.event_id = %s
    """, (contestant_id, event_id))
    judges = cursor.fetchall()

    judge_scores = {}
    for judge in judges:
        judge_id = judge['judge_id']
        cursor.execute("""
            SELECT SUM(v.score) as total
            FROM votes v
            WHERE v.judge_id = %s AND v.contestant_id = %s AND v.event_id = %s
        """, (judge_id, contestant_id, event_id))
        result = cursor.fetchone()
        total = float(result['total']) if result and result['total'] else 0.0
        judge_scores[judge_id] = {
            'judge_name': judge['name'],
            'total_score': round(total, 1)
        }

    conn.close()
    return judge_scores

# Helper: Get detailed judge scores for a contestant including per-criterion scores
def get_detailed_judge_scores(contestant_id, event_id):
    """
    Retrieve detailed judge scores for a contestant, including scores per criterion.
    Returns a dict: {judge_id: {judge_name, total_score, criteria_scores: {criterion_name: score}}}
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT DISTINCT v.judge_id, u.name
        FROM votes v
        JOIN users u ON v.judge_id = u.id
        WHERE v.contestant_id = %s AND v.event_id = %s
    """, (contestant_id, event_id))
    judges = cursor.fetchall()

    judge_scores = {}
    for judge in judges:
        judge_id = judge['judge_id']
        # Get total score
        cursor.execute("""
            SELECT SUM(v.score) as total
            FROM votes v
            WHERE v.judge_id = %s AND v.contestant_id = %s AND v.event_id = %s
        """, (judge_id, contestant_id, event_id))
        result = cursor.fetchone()
        total = float(result['total']) if result and result['total'] else 0.0

        # Get per-criterion scores
        cursor.execute("""
            SELECT c.name as criterion_name, v.score
            FROM votes v
            JOIN criteria c ON v.criterion_id = c.id
            WHERE v.judge_id = %s AND v.contestant_id = %s AND v.event_id = %s
            ORDER BY c.name
        """, (judge_id, contestant_id, event_id))
        criteria_scores = cursor.fetchall()
        criteria_dict = {cs['criterion_name']: float(cs['score']) for cs in criteria_scores}

        judge_scores[judge_id] = {
            'judge_name': judge['name'],
            'total_score': total,
            'criteria_scores': criteria_dict
        }

    conn.close()
    return judge_scores

# Helper: Calculate overall average for a contestant (average of all judge totals)
def calculate_average(contestant_id, event_id):
    """
    Calculate the overall average score for a contestant.
    This is the average of each judge's total score.
    Returns the rounded average.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    # Get all distinct judges who voted for this contestant
    cursor.execute("""
        SELECT DISTINCT v.judge_id
        FROM votes v
        WHERE v.contestant_id = %s AND v.event_id = %s
    """, (contestant_id, event_id))
    judges = cursor.fetchall()
    
    if not judges:
        conn.close()
        return 0.0
    
    # Calculate each judge's total score
    judge_totals = []
    for judge in judges:
        judge_id = judge['judge_id']
        cursor.execute("""
            SELECT SUM(v.score) as total
            FROM votes v
            WHERE v.judge_id = %s AND v.contestant_id = %s AND v.event_id = %s
        """, (judge_id, contestant_id, event_id))
        result = cursor.fetchone()
        total = float(result['total']) if result and result['total'] else 0.0
        judge_totals.append(total)
    
    conn.close()
    
    # Overall average = sum of all judge totals / number of judges
    if judge_totals:
        overall_average = sum(judge_totals) / len(judge_totals)
        return round(overall_average, 1)
    return 0.0


# Helper: Compute rankings for a list of contestant dicts based on an average field.
def compute_rankings(items, avg_field='average', rank_field='rank', label_field='rank_label', medal_field='medal', max_label_rank=None):
    # Defensive copy of averages and ensure numeric
    for it in items:
        try:
            it['_avg_val'] = float(it.get(avg_field, 0) or 0)
        except Exception:
            it['_avg_val'] = 0.0
    # Sort by average descending, stable
    items.sort(key=lambda x: x['_avg_val'], reverse=True)

    def ordinal(n):
        if 10 <= n % 100 <= 20:
            suffix = 'th'
        else:
            suffix = {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
        return f"{n}{suffix}"

    # Emojis for rankings
    rank_emojis = {
        1: '🥇',
        2: '🥈',
        3: '🥉',
        4: '4th',
        5: '5th',
        6: '6th',
        7: '7th',
    }

    # Standard competition ranking: ties share the same rank; next rank increases by number of tied items
    current_rank = 1
    i = 0
    n = len(items)
    while i < n:
        # Find tie group (same average)
        j = i + 1
        while j < n and abs(items[j]['_avg_val'] - items[i]['_avg_val']) < 1e-9:
            j += 1
        group_size = j - i
        # Assign same rank to all in group
        for k in range(i, j):
            items[k][rank_field] = current_rank
            # Only assign a visible label/medal if within the max_label_rank (if provided)
            if max_label_rank is None or current_rank <= max_label_rank:
                items[k][label_field] = rank_emojis.get(current_rank, '')
                items[k][medal_field] = rank_emojis.get(current_rank, '') if current_rank <= 3 else ''
            else:
                items[k][label_field] = ''
                items[k][medal_field] = ''
        # Advance
        current_rank += group_size
        i = j

    # Clean up temp field
    for it in items:
        if '_avg_val' in it:
            del it['_avg_val']
    return items

# Helper: Check if judge has finalized votes for the event
def is_vote_finalized(judge_id, event_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT finalized FROM judge_finalizations WHERE judge_id = %s AND event_id = %s", (judge_id, event_id))
    result = cursor.fetchone()
    conn.close()
    return result['finalized'] if result else False

# Helper: Check if criteria are finalized for the event
def is_criteria_finalized(event_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT criteria_finalized FROM events WHERE id = %s", (event_id,))
    result = cursor.fetchone()
    conn.close()
    return result['criteria_finalized'] if result else False


# Helper: Check if all judges assigned to an event have finalized their votes
def get_unfinalized_judges(event_id):
    """
    Get list of judges assigned to event who have NOT finalized votes.
    Returns list of judge dicts {id, name}.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT DISTINCT u.id, u.name
        FROM users u
        JOIN event_judges ej ON u.id = ej.judge_id
        LEFT JOIN judge_finalizations jf ON u.id = jf.judge_id AND jf.event_id = %s AND jf.finalized = TRUE
        WHERE ej.event_id = %s AND u.role = 'judge' AND jf.judge_id IS NULL
        ORDER BY u.name
    """, (event_id, event_id))
    unfinalized = cursor.fetchall()
    conn.close()
    return unfinalized

def all_judges_finalized(event_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    # Count assigned judges for the event
    cursor.execute("SELECT COUNT(*) as cnt FROM event_judges WHERE event_id = %s", (event_id,))
    assigned = cursor.fetchone()
    assigned_count = assigned['cnt'] if assigned else 0
    # Count finalized judge_finalizations for the event
    cursor.execute("SELECT COUNT(*) as cnt FROM judge_finalizations WHERE event_id = %s AND finalized = TRUE", (event_id,))
    finalized = cursor.fetchone()
    finalized_count = finalized['cnt'] if finalized else 0
    conn.close()
    return assigned_count > 0 and finalized_count >= assigned_count

# Route: Login
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        conn.close()
        if user and check_password(user['password'], password):
            if user['role'] == 'contestant':
                flash('Contestants cannot login')
                return redirect(url_for('login'))
            session['user_id'] = user['id']
            return redirect(url_for(user['role'] + '_dashboard'))
        flash('Invalid credentials')
    return render_template('login.html')

# Route: Logout
@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('login'))

# Route: Change Password (for all users except judge and staff)
@app.route('/change_password', methods=['GET', 'POST'])
def change_password():
    user = get_current_user()
    if not user:
        return redirect(url_for('login'))
    if user['role'] in ['judge', 'staff']:
        flash('Change password is not allowed for judges and staff.')
        return redirect(url_for(user['role'] + '_dashboard'))
    if request.method == 'POST':
        old_password = request.form['old_password']
        new_password = request.form['new_password']
        repeat_password = request.form['repeat_password']
        if not check_password(user['password'], old_password):
            flash('Old password is incorrect')
        elif new_password != repeat_password:
            flash('New passwords do not match')
        elif len(new_password) < 6:  # Optional: Add minimum length
            flash('New password must be at least 6 characters')
        else:
            hashed_new = hash_password(new_password)
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("UPDATE users SET password = %s WHERE id = %s", (hashed_new, user['id']))
            conn.commit()
            conn.close()
            flash('Password changed successfully')
            return redirect(url_for(user['role'] + '_dashboard'))
    return render_template('change_password.html', user_role=user['role'], current_user=user)

# Admin Dashboard
@app.route('/admin_dashboard')
def admin_dashboard():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users")
    users = cursor.fetchall()
    # Dashboard metrics should count all events regardless of status.
    cursor.execute("SELECT * FROM events")
    events = cursor.fetchall()
    cursor.execute("SELECT * FROM contestants")
    all_contestants = cursor.fetchall()
    cursor.execute("SELECT * FROM criteria")
    all_criteria = cursor.fetchall()
    cursor.execute("SELECT * FROM settings LIMIT 1")
    settings = cursor.fetchone()
    current_event = None
    if settings and settings['current_event_id']:
        cursor.execute("SELECT * FROM events WHERE id = %s", (settings['current_event_id'],))
        current_event = cursor.fetchone()
    selected_event = None
    contestants = []
    criteria = []
    if event_id:
        cursor.execute("SELECT * FROM events WHERE id = %s", (event_id,))
        selected_event = cursor.fetchone()
        if selected_event:
            cursor.execute("SELECT * FROM criteria WHERE event_id = %s ORDER BY name", (event_id,))
            criteria = cursor.fetchall()
            cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
            contestants = cursor.fetchall()
            for c in contestants:
                # Always compute partial average based on available scores
                c['average_score'] = calculate_average(c['id'], event_id)

                # Get judges who voted for this contestant
                cursor.execute("""
                    SELECT DISTINCT u.name
                    FROM votes v
                    JOIN users u ON v.judge_id = u.id
                    WHERE v.contestant_id = %s AND v.event_id = %s
                """, (c['id'], event_id))
                judges = cursor.fetchall()
                c['judges'] = [j['name'] for j in judges]

                # Always show detailed judge scores for admin
                judge_scores = get_detailed_judge_scores(c['id'], event_id)
                c['judge_scores'] = judge_scores

            # Always sort and rank based on partial averages (real-time monitoring)
            contestants = sorted(contestants, key=lambda x: float(x['average_score'] or 0), reverse=True)
            compute_rankings(contestants, avg_field='average_score', max_label_rank=7)


    conn.close()
    return render_template('admin_dashboard.html', users=users, events=events, contestants=contestants, criteria=criteria, settings=settings, current_event=current_event, current_user=user, selected_event=selected_event, all_contestants=all_contestants, all_criteria=all_criteria, all_judges_finalized=all_judges_finalized(event_id) if event_id else False)



# Route: Create Account (separate page)
@app.route('/create_account', methods=['GET', 'POST'])
def create_account():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    if request.method == 'POST':
        name = request.form['name']
        username = request.form['username']
        password = hash_password(request.form['password'])
        role = request.form['role'].lower()
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("INSERT INTO users (name, username, password, role) VALUES (%s, %s, %s, %s)",
                           (name, username, password, role))
            conn.commit()
            flash('User created successfully')
        except mysql.connector.IntegrityError:
            flash('Username already exists')
        finally:
            conn.close()
        return redirect(url_for('admin_dashboard'))
    return render_template('create_account.html', current_user=user)

# Route: Edit User
@app.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
def edit_user(user_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    if request.method == 'POST':
        name = request.form['name']
        username = request.form['username']
        role = request.form['role']
        allowed_roles = ['admin', 'staff', 'judge']
        if role not in allowed_roles:
            flash('Invalid role selected')
            conn.close()
            return redirect(url_for('edit_user', user_id=user_id))
        new_password = request.form.get('new_password', '').strip()
        repeat_password = request.form.get('repeat_password', '').strip()

        if new_password or repeat_password:
            if new_password != repeat_password:
                flash('New passwords do not match')
                conn.close()
                return redirect(url_for('edit_user', user_id=user_id))
            if len(new_password) < 6:
                flash('New password must be at least 6 characters')
                conn.close()
                return redirect(url_for('edit_user', user_id=user_id))

        try:
            if new_password:
                hashed_password = hash_password(new_password)
                cursor.execute("UPDATE users SET name=%s, username=%s, role=%s, password=%s WHERE id=%s",
                               (name, username, role, hashed_password, user_id))
            else:
                cursor.execute("UPDATE users SET name=%s, username=%s, role=%s WHERE id=%s",
                               (name, username, role, user_id))
            conn.commit()
            flash('User updated successfully')
            return redirect(url_for('admin_dashboard'))
        except mysql.connector.IntegrityError:
            flash('Username already exists')
            return redirect(url_for('edit_user', user_id=user_id))
        finally:
            conn.close()
    cursor.execute("SELECT * FROM users WHERE id=%s", (user_id,))
    edit_user_data = cursor.fetchone()
    conn.close()
    return render_template('edit_user.html', user_data=edit_user_data)

#Route: Delete User
@app.route('/delete_user/<int:user_id>')
def delete_user(user_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor()
    # Delete associated judge_finalizations first to avoid foreign key constraint
    cursor.execute("DELETE FROM judge_finalizations WHERE judge_id = %s", (user_id,))
    # Delete associated event_judges to avoid foreign key constraint
    cursor.execute("DELETE FROM event_judges WHERE judge_id = %s", (user_id,))
    # Delete associated votes first to avoid foreign key constraint
    cursor.execute("DELETE FROM votes WHERE judge_id = %s OR contestant_id = %s", (user_id, user_id))
    # If logs table still exists, delete associated logs too
    cursor.execute("DELETE FROM activity_logs WHERE user_id = %s", (user_id,))
    cursor.execute("DELETE FROM users WHERE id=%s", (user_id,))
    conn.commit()
    conn.close()
    flash('User deleted successfully')
    return redirect(url_for('admin_dashboard'))

# Route: View User Profile
@app.route('/view_user/<int:user_id>')
def view_user(user_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE id=%s", (user_id,))
    profile_user = cursor.fetchone()
    conn.close()
    return render_template('view_user.html', profile_user=profile_user)

# Admin: View Tabulation
@app.route('/view_tabulation')
def view_tabulation():
    user = get_current_user()
    if not user or user['role'] not in ['admin', 'staff']:
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM events WHERE status IN ('enabled', 'on-going', 'ongoing', 'completed')")
    events = cursor.fetchall()
    event_judges = []
    if not events:
        # No events available
        conn.close()
        return render_template('tabulation.html', tabulation=[], events=[], selected_event=None, current_user=user, event_judges=[])
    if not event_id:
        # Show selection
        conn.close()
        return render_template('tabulation.html', tabulation=[], events=events, selected_event=None, current_user=user, event_judges=[])
    if event_id not in [e['id'] for e in events]:
        flash('Invalid event selected.')
        conn.close()
        return redirect(url_for('view_tabulation'))
    cursor.execute("SELECT * FROM events WHERE id = %s", (event_id,))
    selected_event = cursor.fetchone()
    cursor.execute("""
        SELECT u.id, u.name
        FROM users u
        JOIN event_judges ej ON u.id = ej.judge_id
        WHERE ej.event_id = %s
        ORDER BY u.name
    """, (event_id,))
    event_judges = cursor.fetchall()
    cursor.execute("SELECT * FROM criteria WHERE event_id = %s ORDER BY name", (event_id,))
    criteria = cursor.fetchall()
    cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
    contestants = cursor.fetchall()
    for c in contestants:
# Always compute partial average based on available scores
        c['average_score'] = calculate_average(c['id'], event_id)

        # Get judges who voted for this contestant
        cursor.execute("""
            SELECT DISTINCT u.name
            FROM votes v
            JOIN users u ON v.judge_id = u.id
            WHERE v.contestant_id = %s AND v.event_id = %s
        """, (c['id'], event_id))
        judges = cursor.fetchall()
        c['judges'] = [j['name'] for j in judges]

        # Always show detailed judge scores for staff real-time monitoring (admin already had it)
        judge_scores = get_detailed_judge_scores(c['id'], event_id)
        c['judge_scores'] = judge_scores

# Always sort and rank based on partial averages for real-time monitoring
    contestants = sorted(contestants, key=lambda x: float(x['average_score'] or 0), reverse=True)
    compute_rankings(contestants, avg_field='average_score', max_label_rank=7)

    # Use same keys as staff_dashboard contestants
    tabulation = contestants

    conn.close()
    judges_finalized = all_judges_finalized(event_id)
    awaiting_finalization = not judges_finalized
    return render_template('tabulation.html', tabulation=tabulation, events=events, selected_event=selected_event, current_user=user, all_judges_finalized=judges_finalized, awaiting_finalization=awaiting_finalization, criteria=criteria, event_judges=event_judges)

# Admin: Lock/Unlock Voting
@app.route('/toggle_lock')
def toggle_lock():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE settings SET voting_locked = NOT voting_locked")
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard'))

# Admin: Toggle Event-Specific Voting Lock
@app.route('/toggle_event_lock/<int:event_id>')
def toggle_event_lock(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE events SET voting_locked = NOT voting_locked WHERE id = %s", (event_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('manage_events'))

# Admin: Finalize
@app.route('/finalize')
def finalize():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE settings SET finalized = TRUE")
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard'))

# Admin: Manage Events
@app.route('/manage_events')
def manage_events():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM events")
    events = cursor.fetchall()
    cursor.execute("SELECT current_event_id FROM settings WHERE id = 1")
    settings = cursor.fetchone()
    current_event_id = settings.get('current_event_id') if settings else None
    current_event = None
    if current_event_id:
        cursor.execute("SELECT * FROM events WHERE id = %s", (current_event_id,))
        current_event = cursor.fetchone()
    conn.close()
    response = make_response(render_template('manage_events.html', events=events, current_event_id=current_event_id, current_event=current_event, current_user=user, settings=settings))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# Admin: Add Event
@app.route('/add_event', methods=['POST'])
def add_event():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    title = request.form['title']
    description = request.form.get('description', '')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO events (title, description) VALUES (%s, %s)", (title, description))
    conn.commit()
    conn.close()
    flash('Event added successfully')
    return redirect(url_for('manage_events'))

# Admin: Set Current Event
@app.route('/set_current_event/<int:event_id>')
def set_current_event(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event or event['status'] != 'enabled':
        flash('Cannot set a disabled event as current')
        conn.close()
        return redirect(url_for('manage_events'))
    cursor.execute("UPDATE settings SET current_event_id = %s, voting_locked = FALSE, finalized = FALSE WHERE id = 1", (event_id,))
    cursor.execute("UPDATE events SET status = 'on-going' WHERE id = %s", (event_id,))
    conn.commit()
    conn.close()
    flash('Event started and set to on-going')
    return redirect(url_for('manage_events'))

# Admin: Toggle Event Status
@app.route('/toggle_event_status/<int:event_id>')
def toggle_event_status(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if event:
        old_status = event['status']
        new_status = 'disabled' if old_status == 'enabled' else 'enabled'
        cursor.execute("UPDATE events SET status = %s WHERE id = %s", (new_status, event_id))
        conn.commit()
        flash(f'Event status changed from {old_status} to {new_status}')
    else:
        flash('Event not found')
    conn.close()
    return redirect(url_for('manage_events'))

# Admin: Set Event Status to On-going
@app.route('/set_event_ongoing/<int:event_id>')
def set_event_ongoing(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if event:
        old_status = event['status']
        if old_status in ['disabled', 'enabled']:
            cursor.execute("UPDATE events SET status = 'on-going' WHERE id = %s", (event_id,))
            conn.commit()
            flash(f'Event status changed from {old_status} to on-going')
        else:
            flash('Cannot set event to on-going from its current status')
    else:
        flash('Event not found')
    conn.close()
    return redirect(url_for('manage_events'))

# Admin: Set Event Status to Completed
@app.route('/set_event_completed/<int:event_id>')
def set_event_completed(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if event:
        old_status = event['status']
        if old_status == 'on-going':
            cursor.execute("UPDATE events SET status = 'completed' WHERE id = %s", (event_id,))
            conn.commit()
            flash(f'Event status changed from {old_status} to completed')
        else:
            flash('Cannot set event to completed from its current status')
    else:
        flash('Event not found')
    conn.close()
    return redirect(url_for('manage_events'))

# Admin: Delete Event
@app.route('/delete_event/<int:event_id>')
def delete_event(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    # Check if the event is the current event
    cursor.execute("SELECT current_event_id FROM settings WHERE id = 1")
    settings = cursor.fetchone()
    if settings and settings['current_event_id'] == event_id:
        # Set current_event_id to NULL if deleting the current event
        cursor.execute("UPDATE settings SET current_event_id = NULL WHERE id = 1")
    # Delete associated judge_finalizations first
    cursor.execute("DELETE FROM judge_finalizations WHERE event_id = %s", (event_id,))
    # Delete associated votes first
    cursor.execute("DELETE FROM votes WHERE event_id = %s", (event_id,))
    # Delete associated criteria
    cursor.execute("DELETE FROM criteria WHERE event_id = %s", (event_id,))
    # Delete associated contestants
    cursor.execute("DELETE FROM contestants WHERE event_id = %s", (event_id,))
    # Delete the event
    cursor.execute("DELETE FROM events WHERE id = %s", (event_id,))
    conn.commit()
    conn.close()
    flash('Event deleted successfully')
    return redirect(url_for('manage_events'))



# Admin: Edit Event
@app.route('/edit_event/<int:event_id>', methods=['GET', 'POST'])
def edit_event(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event_status = cursor.fetchone()

    if request.method == 'POST':
        cursor.execute("SELECT * FROM events WHERE id = %s", (event_id,))
        event = cursor.fetchone()
        # If event is finalized, prevent editing
        if event and event.get('finalized', False):
            flash('Event is finalized and cannot be edited. You can only unfinalize it.')
            conn.close()
            return redirect(url_for('edit_event', event_id=event_id))
        title = request.form['title']
        description = request.form.get('description', '')
        cursor.execute("UPDATE events SET title = %s, description = %s WHERE id = %s", (title, description, event_id))
        # Collect all weights to validate total <= 100
        total_weight = 0.0
        # Handle existing criteria updates
        cursor.execute("SELECT id FROM criteria WHERE event_id = %s", (event_id,))
        existing_criteria = cursor.fetchall()
        for c in existing_criteria:
            if 'weight' in c and c['weight'] is not None:
                try:
                    c['weight'] = float(c['weight'])
                except Exception:
                    pass
        for crit in existing_criteria:
            crit_id = crit['id']
            if 'delete_criterion_' + str(crit_id) in request.form:
                # Skip deleted criteria
                pass
            else:
                name = request.form.get('edit_name_' + str(crit_id))
                weight = request.form.get('edit_weight_' + str(crit_id))
                if name and weight:
                    total_weight += float(weight)
        # Handle new criteria
        new_names = request.form.getlist('new_criterion_name[]')
        new_weights = request.form.getlist('new_criterion_weight[]')
        valid_new_criteria = []
        for name, weight in zip(new_names, new_weights):
            if name.strip():
                try:
                    weight_val = float(weight)
                    if weight_val <= 0:
                        flash(f'Weight must be positive for criterion "{name.strip()}".')
                        continue
                    total_weight += weight_val
                    valid_new_criteria.append((name.strip(), weight_val))
                except ValueError:
                    flash(f'Invalid weight for criterion "{name.strip()}".')
                    continue
        # Validate total weight
        if total_weight > 100:
            flash('Total criteria percentage cannot exceed 100%.')
            conn.close()
            return redirect(url_for('edit_event', event_id=event_id))
        # Proceed with updates
        for crit in existing_criteria:
            crit_id = crit['id']
            if 'delete_criterion_' + str(crit_id) in request.form:
                cursor.execute("DELETE FROM criteria WHERE id = %s", (crit_id,))
            else:
                name = request.form.get('edit_name_' + str(crit_id))
                weight = request.form.get('edit_weight_' + str(crit_id))
                if name and weight:
                    cursor.execute("UPDATE criteria SET name = %s, weight = %s WHERE id = %s", (name.strip(), float(weight), crit_id))
        for name, weight in valid_new_criteria:
            cursor.execute("INSERT INTO criteria (name, weight, category, event_id) VALUES (%s, %s, '', %s)", (name, weight, event_id))
        # Handle judge assignment
        assigned_judges = request.form.getlist('assigned_judges')
        # Remove existing assignments
        cursor.execute("DELETE FROM event_judges WHERE event_id = %s", (event_id,))
        # Add new assignments
        for judge_id in assigned_judges:
            cursor.execute("INSERT INTO event_judges (event_id, judge_id) VALUES (%s, %s)", (event_id, judge_id))
        conn.commit()
        conn.close()
        flash('Event updated successfully')
        return redirect(url_for('edit_event', event_id=event_id))
    cursor.execute("SELECT * FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event:
        flash('Event not found')
        conn.close()
        return redirect(url_for('manage_events'))
    cursor.execute("SELECT * FROM criteria WHERE event_id = %s ORDER BY category, name", (event_id,))
    criteria = cursor.fetchall()
    for c in criteria:
        if 'weight' in c and c['weight'] is not None:
            try:
                c['weight'] = float(c['weight'])
            except Exception:
                pass
    total_weight = sum(c['weight'] for c in criteria)
    cursor.execute("SELECT current_event_id FROM settings LIMIT 1")
    settings = cursor.fetchone()
    current_event_id = settings['current_event_id'] if settings else None
    cursor.execute("SELECT * FROM users WHERE role = 'judge'")
    all_judges = cursor.fetchall()
    cursor.execute("SELECT judge_id FROM event_judges WHERE event_id = %s", (event_id,))
    assigned_judges = cursor.fetchall()
    assigned_judge_ids = [j['judge_id'] for j in assigned_judges]
    conn.close()
    criteria_finalized = is_criteria_finalized(event_id)
    response = make_response(render_template('edit_event.html', event=event, criteria=criteria, total_weight=total_weight, current_event_id=current_event_id, current_user=user, all_judges=all_judges, assigned_judge_ids=assigned_judge_ids, criteria_finalized=criteria_finalized))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# Admin: Toggle Criteria Finalization
@app.route('/toggle_criteria_finalization/<int:event_id>')
def toggle_criteria_finalization(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT criteria_finalized FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if event:
        new_status = not event['criteria_finalized']
        cursor.execute("UPDATE events SET criteria_finalized = %s WHERE id = %s", (new_status, event_id))
        conn.commit()
        flash('Criteria ' + ('finalized' if new_status else 'unfinalized'))
    conn.close()
    return redirect(url_for('edit_event', event_id=event_id))

# Admin: Manage Contestants
@app.route('/manage_contestants')
def manage_contestants():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM events WHERE status IN ('enabled', 'completed')")
    events = cursor.fetchall()
    if event_id:
        cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
        contestants = cursor.fetchall()
        selected_event = next((e for e in events if e['id'] == event_id), None)
        # Compute average scores if all judges have finalized
        if selected_event and all_judges_finalized(event_id):
            for c in contestants:
                c['average_score'] = calculate_average(c['id'], event_id)
        else:
            for c in contestants:
                c['average_score'] = None
    else:
        contestants = []
        selected_event = None
    conn.close()
    return render_template('manage_contestants.html', contestants=contestants, events=events, selected_event=selected_event, current_user=user)

# Admin: Add Contestant
@app.route('/add_contestant', methods=['POST'])
def add_contestant():
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    name = request.form['name']
    team_name = request.form['team_name']
    contestant_number = request.form['contestant_number']
    age = int(request.form['age'])
    motto = request.form.get('motto', '')
    color = request.form['color']
    event_id = int(request.form['event_id'])
    picture = request.files.get('picture')
    picture_filename = None
    if picture and allowed_file(picture.filename):
        picture_filename = secure_filename(picture.filename)
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        picture.save(os.path.join(app.config['UPLOAD_FOLDER'], picture_filename))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if event and event['status'] == 'completed':
        conn.close()
        flash('Cannot add contestant. Event is completed.')
        return redirect(url_for('manage_contestants', event_id=event_id))

    cursor.execute("INSERT INTO contestants (name, team_name, contestant_number, age, motto, color, picture, event_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                   (name, team_name, contestant_number, age, motto, color, picture_filename, event_id))
    conn.commit()
    conn.close()
    flash('Contestant added successfully')
    return redirect(url_for('manage_contestants', event_id=event_id))

# Admin: Edit Contestant
@app.route('/edit_contestant/<int:contestant_id>', methods=['GET', 'POST'])
def edit_contestant(contestant_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT event_id FROM contestants WHERE id=%s", (contestant_id,))
    contestant = cursor.fetchone()
    if contestant:
        cursor.execute("SELECT status FROM events WHERE id = %s", (contestant['event_id'],))
        event = cursor.fetchone()
        if event and event['status'] == 'completed':
            conn.close()
            flash('Cannot edit contestant. Event is completed.')
            return redirect(url_for('manage_contestants', event_id=contestant['event_id']))
    if request.method == 'POST':
        name = request.form['name']
        team_name = request.form['team_name']
        contestant_number = request.form['contestant_number']
        age = int(request.form['age'])
        motto = request.form.get('motto', '')
        color = request.form['color']
        picture = request.files.get('picture')
        picture_filename = request.form.get('existing_picture')
        if picture and allowed_file(picture.filename):
            picture_filename = secure_filename(picture.filename)
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            picture.save(os.path.join(app.config['UPLOAD_FOLDER'], picture_filename))
        cursor.execute("UPDATE contestants SET name=%s, team_name=%s, contestant_number=%s, age=%s, motto=%s, color=%s, picture=%s WHERE id=%s",
                       (name, team_name, contestant_number, age, motto, color, picture_filename, contestant_id))
        conn.commit()
        # Get the event_id of the updated contestant to redirect back to the manage page for that event
        cursor.execute("SELECT event_id FROM contestants WHERE id=%s", (contestant_id,))
        updated_contestant = cursor.fetchone()
        conn.close()
        flash('Contestant updated successfully')
        return redirect(url_for('manage_contestants', event_id=updated_contestant['event_id']))
    cursor.execute("SELECT * FROM contestants WHERE id=%s", (contestant_id,))
    contestant = cursor.fetchone()
    conn.close()
    return render_template('edit_contestant.html', contestant=contestant, current_user=user)

# Admin: Delete Contestant
@app.route('/delete_contestant/<int:contestant_id>')
def delete_contestant(contestant_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT event_id FROM contestants WHERE id=%s", (contestant_id,))
    contestant = cursor.fetchone()
    if contestant:
        cursor.execute("SELECT status FROM events WHERE id = %s", (contestant['event_id'],))
        event = cursor.fetchone()
        if event and event['status'] == 'completed':
            conn.close()
            flash('Cannot delete contestant. Event is completed.')
            return redirect(url_for('manage_contestants', event_id=contestant['event_id']))
    cursor.execute("DELETE FROM votes WHERE contestant_id = %s", (contestant_id,))
    cursor.execute("DELETE FROM contestants WHERE id=%s", (contestant_id,))
    conn.commit()
    conn.close()
    flash('Contestant deleted successfully')
    return redirect(url_for('manage_contestants'))

# Staff Dashboard
@app.route('/staff_dashboard')
def staff_dashboard():
    user = get_current_user()
    if not user or user['role'] != 'staff':
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT voting_locked FROM settings LIMIT 1")
    settings = cursor.fetchone()
    global_voting_locked = settings['voting_locked'] if settings else False
    if global_voting_locked:
        cursor.execute("SELECT * FROM events WHERE status IN ('enabled', 'completed')")
    else:
        cursor.execute("SELECT * FROM events WHERE status IN ('enabled', 'on-going', 'completed')")
    events = cursor.fetchall()
    criteria = []
    event_judges = []
    if event_id:
        cursor.execute("SELECT * FROM events WHERE id = %s", (event_id,))
        selected_event = cursor.fetchone()
        # Check if voting is locked for this event
        event_voting_locked = selected_event.get('voting_locked', False) if selected_event else False
        if global_voting_locked or event_voting_locked:
            flash('Voting is locked for this event.')
            conn.close()
            return redirect(url_for('staff_dashboard'))
        cursor.execute("SELECT * FROM criteria WHERE event_id = %s ORDER BY name", (event_id,))
        criteria = cursor.fetchall()
        cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
        contestants = cursor.fetchall()
        for c in contestants:
            # Always compute partial average for real-time staff monitoring
            c['average_score'] = calculate_average(c['id'], event_id)


            # Get judges who voted for this contestant
            cursor.execute("""
                SELECT DISTINCT u.name
                FROM votes v
                JOIN users u ON v.judge_id = u.id
                WHERE v.contestant_id = %s AND v.event_id = %s
            """, (c['id'], event_id))
            judges = cursor.fetchall()
            c['judges'] = [j['name'] for j in judges]

# Always show detailed judge scores for real-time monitoring (partial scores OK)
            judge_scores = get_detailed_judge_scores(c['id'], event_id)
            c['judge_scores'] = judge_scores

        # Always sort and rank based on partial averages for real-time monitoring
        contestants = sorted(contestants, key=lambda x: float(x['average_score'] or 0), reverse=True)
        compute_rankings(contestants, avg_field='average_score', max_label_rank=7)


        # Fetch judges assigned to the event for the "Show Judges" button
        cursor.execute("""
            SELECT u.name, u.id
            FROM users u
            JOIN event_judges ej ON u.id = ej.judge_id
            WHERE ej.event_id = %s AND u.role = 'judge'
        """, (event_id,))
        event_judges = cursor.fetchall()
    else:
        selected_event = None
        contestants = []
    conn.close()
    judges_finalized = all_judges_finalized(event_id) if event_id else False
    awaiting_finalization = not judges_finalized if event_id else False
    return render_template('staff_dashboard.html', current_user=user, events=events, selected_event=selected_event, contestants=contestants, criteria=criteria, awaiting_finalization=awaiting_finalization, all_judges_finalized=judges_finalized, voting_locked=global_voting_locked, event_voting_locked=event_voting_locked if event_id else False, event_judges=event_judges)


# Staff: Download .txt
@app.route('/download_txt')
def download_txt():
    user = get_current_user()
    if not user or user['role'] != 'staff':
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    if not event_id:
        flash('No event selected')
        return redirect(url_for('staff_dashboard'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event or event['status'] not in ('enabled', 'completed'):
        flash('Invalid event')
        conn.close()
        return redirect(url_for('staff_dashboard'))
    cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
    contestants = cursor.fetchall()
    tabulation = []
    for c in contestants:
        avg = calculate_average(c['id'], event_id)
        # Get judges who voted for this contestant
        cursor.execute("""
            SELECT DISTINCT u.name
            FROM votes v
            JOIN users u ON v.judge_id = u.id
            WHERE v.contestant_id = %s AND v.event_id = %s
        """, (c['id'], event_id))
        judges = cursor.fetchall()
        judge_names = ', '.join([j['name'] for j in judges])
        
        contestant_data = {
            'name': c['name'],
            'team': c['team_name'],
            'number': c['contestant_number'],
            'average': avg,
            'color': c['color'],
            'judges': judge_names,
            'contestant_id': c['id']
        }
        
        # Add detailed individual judge scores if all judges have finalized
        if all_judges_finalized(event_id):
            judge_scores = get_detailed_judge_scores(c['id'], event_id)
            contestant_data['judge_scores'] = judge_scores
        
        tabulation.append(contestant_data)
    
    # Sort by average descending (highest first)
    tabulation.sort(key=lambda x: x['average'], reverse=True)
    # Compute rankings only when all judges finalized; limit visible labels to top 7
    if all_judges_finalized(event_id):
        compute_rankings(tabulation, avg_field='average', max_label_rank=7)
    else:
        for t in tabulation:
            t['rank'] = None
            t['rank_label'] = ''
            t['medal'] = ''
    
    output = "Tabulation Results\n\n"
    
    # Add individual judge scores if all judges finalized
    if all_judges_finalized(event_id):
        output += "Individual Judge Scores and Overall Average:\n"
        output += "=" * 100 + "\n"
        for t in tabulation:
            output += f"\nRank: {(t.get('medal', '') + ' ' + t.get('rank_label', '')).strip() if t['rank'] else 'TBD'}\n"
            output += f"Name: {t['name']} | Team: {t['team']} | Number: {t['number']}\n"
            output += f"Overall Average: {t['average']}\n"
            if 'judge_scores' in t and t['judge_scores']:
                output += "Judge Scores:\n"
                for judge_id, score_data in t['judge_scores'].items():
                    output += f"  - {score_data['judge_name']}: {score_data['total_score']}\n"
                    if score_data.get('criteria_scores'):
                        for criterion_name, criterion_score in score_data['criteria_scores'].items():
                            output += f"      * {criterion_name}: {criterion_score}\n"
            output += "-" * 100 + "\n"
    else:
        output += "Rank      | Name          | Team          | Number | Average | Color     | Judges\n"
        output += "----------|---------------|---------------|--------|---------|-----------|--------\n"
        for t in tabulation:
            rank_display = (t.get('medal', '') + ' ' + t.get('rank_label', '')).strip()
            output += f"{rank_display:<10} | {t['name'][:13]:<13} | {t['team'][:13]:<13} | {t['number']:<6} | {t['average']:<7} | {t['color'][:9]:<9} | {t['judges']}\n"
            output += "----------|---------------|---------------|--------|---------|-----------|--------\n"
    
    conn.close()
    return send_file(io.BytesIO(output.encode()), as_attachment=True, download_name='tabulation.txt', mimetype='text/plain')

# Judge: Download .txt
@app.route('/judge_download_txt')
def judge_download_txt():
    user = get_current_user()
    if not user or user['role'] != 'judge':
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    if not event_id:
        flash('No event selected')
        return redirect(url_for('judge_dashboard'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event or event['status'] not in ('enabled', 'on-going', 'completed'):
        flash('Invalid event')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
    contestants = cursor.fetchall()
    tabulation = []
    for c in contestants:
        avg = calculate_average(c['id'], event_id)
        # Get judges who voted for this contestant
        cursor.execute("""
            SELECT DISTINCT u.name
            FROM votes v
            JOIN users u ON v.judge_id = u.id
            WHERE v.contestant_id = %s AND v.event_id = %s
        """, (c['id'], event_id))
        judges = cursor.fetchall()
        judge_names = ', '.join([j['name'] for j in judges])
        contestant_data = {
            'name': c['name'],
            'team': c['team_name'],
            'number': c['contestant_number'],
            'average': avg,
            'color': c['color'],
            'judges': judge_names,
            'contestant_id': c['id']
        }

        # Add detailed individual judge scores if all judges have finalized
        if all_judges_finalized(event_id):
            judge_scores = get_detailed_judge_scores(c['id'], event_id)
            contestant_data['judge_scores'] = judge_scores

        tabulation.append(contestant_data)
    # Sort by average descending (highest first)
    tabulation.sort(key=lambda x: x['average'], reverse=True)
    # Compute rankings only when all judges finalized; limit visible labels to top 7
    if all_judges_finalized(event_id):
        compute_rankings(tabulation, avg_field='average', max_label_rank=7)
    else:
        for t in tabulation:
            t['rank'] = None
            t['rank_label'] = ''
            t['medal'] = ''
    output = "Tabulation Results\n\n"
    if all_judges_finalized(event_id):
        output += "Individual Judge Scores and Overall Average:\n"
        output += "=" * 100 + "\n"
        for t in tabulation:
            output += f"\nRank: {(t.get('medal', '') + ' ' + t.get('rank_label', '')).strip() if t['rank'] else 'TBD'}\n"
            output += f"Name: {t['name']} | Team: {t['team']} | Number: {t['number']}\n"
            output += f"Overall Average: {t['average']}\n"
            if 'judge_scores' in t and t['judge_scores']:
                output += "Judge Scores:\n"
                for judge_id, score_data in t['judge_scores'].items():
                    output += f"  - {score_data['judge_name']}: {score_data['total_score']}\n"
                    if score_data.get('criteria_scores'):
                        for criterion_name, criterion_score in score_data['criteria_scores'].items():
                            output += f"      * {criterion_name}: {criterion_score}\n"
            output += "-" * 100 + "\n"
    else:
        output += "Rank      | Name          | Team          | Number | Average | Color     | Judges\n"
        output += "----------|---------------|---------------|--------|---------|-----------|--------\n"
        for t in tabulation:
            rank_display = (t.get('medal', '') + ' ' + t.get('rank_label', '')).strip()
            output += f"{rank_display:<10} | {t['name'][:13]:<13} | {t['team'][:13]:<13} | {t['number']:<6} | {t['average']:<7} | {t['color'][:9]:<9} | {t['judges']}\n"
            output += "----------|---------------|---------------|--------|---------|-----------|--------\n"
    conn.close()
    return send_file(io.BytesIO(output.encode()), as_attachment=True, download_name='tabulation.txt', mimetype='text/plain')

# Edit Votes Dashboard
@app.route('/edit_votes')
def edit_votes():
    user = get_current_user()
    if not user or user['role'] != 'judge':
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    if not event_id:
        flash('No event selected')
        return redirect(url_for('judge_dashboard'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event:
        flash('Invalid event selected.')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    if event['status'] == 'completed':
        flash('This event is completed. Scores are view-only.')
        conn.close()
        return redirect(url_for('judge_dashboard', event_id=event_id))

    cursor.execute("SELECT voting_locked FROM settings LIMIT 1")
    settings = cursor.fetchone()
    global_voting_locked = settings['voting_locked'] if settings else False

    cursor.execute("SELECT voting_locked FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    event_voting_locked = event.get('voting_locked', False) if event else False

    if global_voting_locked or event_voting_locked:
        flash('Voting is locked and cannot be edited')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
    contestants = cursor.fetchall()
    cursor.execute("SELECT * FROM criteria WHERE event_id = %s ORDER BY category, name", (event_id,))
    criteria = cursor.fetchall()
    for c in criteria:
        if 'weight' in c and c['weight'] is not None:
            try:
                c['weight'] = float(c['weight'])
            except Exception:
                pass
    # Group criteria by category
    criteria_by_category = {}
    for crit in criteria:
        cat = crit['category'] or 'Uncategorized'
        if cat not in criteria_by_category:
            criteria_by_category[cat] = []
        criteria_by_category[cat].append(crit)
    # Get voted contestants and their scores
    voted_contestants = []
    for c in contestants:
        cursor.execute("SELECT v.score, cr.id as criterion_id FROM votes v JOIN criteria cr ON v.criterion_id = cr.id WHERE v.judge_id = %s AND v.contestant_id = %s AND v.event_id = %s", (user['id'], c['id'], event_id))
        votes = cursor.fetchall()
        if votes:
            c['votes'] = {v['criterion_id']: v['score'] for v in votes}
            c['average_score'] = calculate_average(c['id'], event_id)
            voted_contestants.append(c)
    # Sort by average score descending (highest first)
    voted_contestants.sort(key=lambda x: x['average_score'], reverse=True)
    # Compute rankings for voted contestants only when all judges finalized
    if all_judges_finalized(event_id):
        compute_rankings(voted_contestants, avg_field='average_score', max_label_rank=7)
    else:
        for t in voted_contestants:
            t['rank'] = None
            t['rank_label'] = ''
            t['medal'] = ''
    vote_finalized = is_vote_finalized(user['id'], event_id)
    conn.close()
    return render_template('edit_votes.html', contestants=voted_contestants, criteria=criteria, criteria_by_category=criteria_by_category, current_user=user, event_id=event_id, event=event, vote_finalized=vote_finalized, display_max=DISPLAY_MAX, event_voting_locked=event_voting_locked)

# Judge: Add/Edit Vote
@app.route('/vote', methods=['POST'])
def vote():
    user = get_current_user()
    if not user or user['role'] != 'judge':
        return redirect(url_for('login'))
    event_id = int(request.form['event_id'])
    contestant_ids = request.form.getlist('contestant_id')
    criterion_ids = request.form.getlist('criterion_id')
    scores = request.form.getlist('score')
    if len(contestant_ids) != len(criterion_ids) or len(criterion_ids) != len(scores):
        flash('Invalid vote data')
        return redirect(url_for('judge_dashboard', event_id=event_id))
    if not criterion_ids:
        flash('No criteria available for voting')
        return redirect(url_for('judge_dashboard', event_id=event_id))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event:
        conn.close()
        flash('Invalid event selected')
        return redirect(url_for('judge_dashboard'))
    if event['status'] == 'completed':
        conn.close()
        flash('This event is completed. Scores are view-only.')
        return redirect(url_for('judge_dashboard', event_id=event_id))
    for i in range(len(criterion_ids)):
        contestant_id = contestant_ids[i]
        criterion_id = criterion_ids[i]
        score_str = scores[i].strip()
        if not score_str:
            continue  # Skip empty scores
        score = float(score_str)
        # Get the criterion weight and event_id
        cursor.execute("SELECT weight, event_id FROM criteria WHERE id = %s", (criterion_id,))
        crit = cursor.fetchone()
        crit_weight = crit['weight'] if crit else None
        event_id_for_vote = crit['event_id'] if crit else event_id
        # Validate score against criterion weight and minimum
        if score < 0:
            flash('Score cannot be negative')
            conn.close()
            return redirect(url_for('judge_dashboard', event_id=event_id))
        if crit_weight and score > crit_weight:
            flash(f'Score cannot exceed {crit_weight} for this criterion')
            conn.close()
            return redirect(url_for('judge_dashboard', event_id=event_id))
        # Store score as-is (no normalization needed)
        normalized_score = score
        cursor.execute("INSERT INTO votes (judge_id, contestant_id, criterion_id, score, event_id) VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE score = %s",
                       (user['id'], contestant_id, criterion_id, normalized_score, event_id_for_vote, normalized_score))
    conn.commit()
    conn.close()
    flash('Votes Submitted Successfully')
    return redirect(url_for('judge_dashboard', event_id=event_id, voted=contestant_id))

# Judge: Edit Vote
@app.route('/edit_vote', methods=['POST'])
def edit_vote():
    user = get_current_user()
    if not user or user['role'] != 'judge':
        return redirect(url_for('login'))
    contestant_id = request.form['contestant_id']
    event_id = int(request.form['event_id'])
    criterion_ids = request.form.getlist('criterion_id')
    scores = request.form.getlist('score')
    if len(criterion_ids) != len(scores):
        flash('Invalid vote data')
        return redirect(url_for('edit_votes', event_id=event_id))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event:
        conn.close()
        flash('Invalid event selected')
        return redirect(url_for('judge_dashboard'))
    if event['status'] == 'completed':
        conn.close()
        flash('This event is completed. Scores are view-only.')
        return redirect(url_for('judge_dashboard', event_id=event_id))
    for i in range(len(criterion_ids)):
        criterion_id = criterion_ids[i]
        score_str = scores[i].strip()
        if not score_str:
            continue  # Skip empty scores
        score = float(score_str)
        # Get the criterion weight and event_id
        cursor.execute("SELECT weight, event_id FROM criteria WHERE id = %s", (criterion_id,))
        crit = cursor.fetchone()
        crit_weight = crit['weight'] if crit else None
        event_id_for_vote = crit['event_id'] if crit else event_id
        # Validate score against criterion weight
        if crit_weight and score > crit_weight:
            flash(f'Score cannot exceed {crit_weight} for this criterion')
            conn.close()
            return redirect(url_for('edit_votes', event_id=event_id))
        # Store score as-is (no normalization needed)
        normalized_score = score
        cursor.execute("INSERT INTO votes (judge_id, contestant_id, criterion_id, score, event_id) VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE score = %s",
                       (user['id'], contestant_id, criterion_id, normalized_score, event_id_for_vote, normalized_score))
    conn.commit()
    conn.close()
    flash('Vote Updated Successfully')
    return redirect(url_for('edit_votes', event_id=event_id))

# Judge Dashboard
@app.route('/judge_dashboard')
def judge_dashboard():
    user = get_current_user()
    if not user or user['role'] != 'judge':
        return redirect(url_for('login'))
    event_id = request.args.get('event_id', type=int)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT voting_locked FROM settings LIMIT 1")
    settings = cursor.fetchone()
    voting_locked = settings['voting_locked'] if settings else False
    if voting_locked:
        cursor.execute("SELECT * FROM events WHERE status IN ('enabled', 'completed')")
    else:
        cursor.execute("SELECT * FROM events WHERE status IN ('enabled', 'on-going', 'completed')")
    events = cursor.fetchall()
    if not events:
        flash('No events available for judging.')
        conn.close()
        return render_template('judge_dashboard.html', contestants=[], criteria=[], events=[], selected_event=None, current_user=user, voting_locked=voting_locked, event_voting_locked=False, event_completed=False)
    if not event_id and events:
        # Show selection if no event selected
        conn.close()
        return render_template('judge_dashboard.html', contestants=[], criteria=[], events=events, selected_event=None, current_user=user, voting_locked=voting_locked, event_voting_locked=False, event_completed=False)
    if event_id not in [e['id'] for e in events]:
        flash('Invalid event selected.')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    cursor.execute("SELECT * FROM events WHERE id = %s", (event_id,))
    selected_event = cursor.fetchone()
    event_completed = selected_event.get('status') == 'completed' if selected_event else False
    # Check if voting is locked for this event
    event_voting_locked = selected_event.get('voting_locked', False) if selected_event else False
    if (voting_locked or event_voting_locked) and not event_completed:
        flash('Voting is locked for this event.')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    # Check if judge is assigned to the event
    cursor.execute("SELECT COUNT(*) as cnt FROM event_judges WHERE event_id = %s AND judge_id = %s", (event_id, user['id']))
    judge_assigned = cursor.fetchone()['cnt'] > 0
    if not judge_assigned:
        flash('You are not assigned to this event.')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
    contestants = cursor.fetchall()
    for c in contestants:
        # Get judges who voted for this contestant
        cursor.execute("""
            SELECT DISTINCT u.name
            FROM votes v
            JOIN users u ON v.judge_id = u.id
            WHERE v.contestant_id = %s AND v.event_id = %s
        """, (c['id'], event_id))
        judges = cursor.fetchall()
        c['judges'] = [j['name'] for j in judges]

        # Add individual judge scores if all judges have finalized (visible to Judge like Staff)
        if all_judges_finalized(event_id):
            judge_scores = get_detailed_judge_scores(c['id'], event_id)
            c['judge_scores'] = judge_scores
    cursor.execute("SELECT * FROM criteria WHERE event_id = %s ORDER BY category, name", (event_id,))
    criteria = cursor.fetchall()
    for c in criteria:
        if 'weight' in c and c['weight'] is not None:
            try:
                c['weight'] = float(c['weight'])
            except Exception:
                pass
    # Fetch judges assigned to the event
    cursor.execute("""
        SELECT u.name, u.id
        FROM users u
        JOIN event_judges ej ON u.id = ej.judge_id
        WHERE ej.event_id = %s AND u.role = 'judge'
    """, (event_id,))
    event_judges = cursor.fetchall()
    selected_event['judges'] = event_judges
    
    # Get unfinalized judges and total
    unfinalized_judges = get_unfinalized_judges(event_id)
    total_judges = len(event_judges)
    # Group criteria by category
    criteria_by_category = {}
    for crit in criteria:
        cat = crit['category'] or ''
        if cat not in criteria_by_category:
            criteria_by_category[cat] = []
        criteria_by_category[cat].append(crit)
    # Get existing votes for each contestant (current judge's votes only)
    total_expected_votes = len(contestants) * len(criteria)
    total_votes_cast = 0
    for c in contestants:
        c['votes'] = {}
        cursor.execute("SELECT criterion_id, score FROM votes WHERE judge_id = %s AND contestant_id = %s AND event_id = %s", (user['id'], c['id'], event_id))
        votes = cursor.fetchall()
        for v in votes:
            c['votes'][v['criterion_id']] = v['score']
        total_votes_cast += len(votes)
        # Calculate average score for the contestant (based on ALL judges, not just current judge)
        c['average_score'] = calculate_average(c['id'], event_id)
    voting_complete = total_votes_cast == total_expected_votes and total_expected_votes > 0
    vote_finalized = is_vote_finalized(user['id'], event_id)
    # Calculate final results: sort contestants by average score descending and assign ranks
    final_results = sorted(contestants, key=lambda x: x['average_score'], reverse=True)
    # Compute rankings for final results and also annotate the contestants list
    if all_judges_finalized(event_id):
        compute_rankings(final_results, avg_field='average_score', max_label_rank=7)
        compute_rankings(contestants, avg_field='average_score', max_label_rank=7)
    else:
        for t in final_results:
            t['rank'] = None
            t['rank_label'] = ''
            t['medal'] = ''
        for t in contestants:
            t['rank'] = None
            t['rank_label'] = ''
            t['medal'] = ''
    conn.close()
    response = make_response(render_template('judge_dashboard.html', contestants=contestants, criteria=criteria, criteria_by_category=criteria_by_category, events=events, selected_event=selected_event, unfinalized_judges=unfinalized_judges, total_judges=total_judges, current_user=user, voting_complete=voting_complete, vote_finalized=vote_finalized, voting_locked=voting_locked, event_voting_locked=event_voting_locked, event_completed=event_completed, final_results=final_results, event_judges=event_judges, display_max=DISPLAY_MAX))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response



# Judge: Submit Vote
@app.route('/submit_vote', methods=['POST'])
def submit_vote():
    user = get_current_user()
    if not user or user['role'] != 'judge':
        return redirect(url_for('login'))
    event_id = int(request.form['event_id'])
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event:
        flash('Invalid event selected')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    if event['status'] == 'completed':
        flash('This event is completed. Scores are view-only.')
        conn.close()
        return redirect(url_for('judge_dashboard', event_id=event_id))
    if is_vote_finalized(user['id'], event_id):
        flash('Votes are already submitted')
        conn.close()
        return redirect(url_for('judge_dashboard', event_id=event_id))
    # Check if voting is complete
    cursor.execute("SELECT * FROM contestants WHERE event_id = %s", (event_id,))
    contestants = cursor.fetchall()
    cursor.execute("SELECT * FROM criteria WHERE event_id = %s", (event_id,))
    criteria = cursor.fetchall()
    for c in criteria:
        if 'weight' in c and c['weight'] is not None:
            try:
                c['weight'] = float(c['weight'])
            except Exception:
                pass
    cursor.execute("SELECT COUNT(*) as count FROM votes WHERE judge_id = %s AND event_id = %s", (user['id'], event_id))
    total_votes_cast = cursor.fetchone()['count']
    if total_votes_cast < 1:
        flash('Cannot submit. At least one score is required.')
        conn.close()
        return redirect(url_for('judge_dashboard', event_id=event_id))
    # Submit (finalize for tracking, but allow edits)
    cursor.execute("INSERT INTO judge_finalizations (judge_id, event_id, finalized, finalized_at) VALUES (%s, %s, TRUE, NOW()) ON DUPLICATE KEY UPDATE finalized = TRUE, finalized_at = NOW()",
                   (user['id'], event_id))
    conn.commit()
    conn.close()
    flash('Votes submitted successfully. You can edit your votes until the admin locks voting.')
    return redirect(url_for('judge_dashboard', event_id=event_id))


# Judge: Unfinalize Vote (allow edit again)
@app.route('/unfinalize_vote', methods=['POST'])
def unfinalize_vote():
    user = get_current_user()
    if not user or user['role'] != 'judge':
        return redirect(url_for('login'))
    event_id = int(request.form['event_id'])
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT status FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if not event:
        flash('Invalid event selected')
        conn.close()
        return redirect(url_for('judge_dashboard'))
    if event['status'] == 'completed':
        flash('This event is completed. Scores are view-only.')
        conn.close()
        return redirect(url_for('judge_dashboard', event_id=event_id))
    cursor.execute("SELECT finalized FROM judge_finalizations WHERE judge_id = %s AND event_id = %s", (user['id'], event_id))
    row = cursor.fetchone()
    if not row or not row.get('finalized'):
        flash('Votes are not finalized.')
        conn.close()
        return redirect(url_for('judge_dashboard', event_id=event_id))
    # Either delete or set finalized to false
    cursor.execute("UPDATE judge_finalizations SET finalized = FALSE WHERE judge_id = %s AND event_id = %s", (user['id'], event_id))
    conn.commit()
    conn.close()
    flash('Votes unlocked for editing. You can now modify your votes.')
    return redirect(url_for('judge_dashboard', event_id=event_id))



# Admin: Finalize Criteria
@app.route('/finalize_criteria/<int:event_id>')
def finalize_criteria(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM criteria WHERE event_id = %s", (event_id,))
    criteria = cursor.fetchall()
    total_weight = sum(c['weight'] for c in criteria)
    cursor.execute("UPDATE events SET criteria_finalized = TRUE WHERE id = %s", (event_id,))
    conn.commit()
    conn.close()
    flash('Criteria finalized successfully.')
    return redirect(url_for('edit_event', event_id=event_id))

# Admin: Unfinalize Criteria
@app.route('/unfinalize_criteria/<int:event_id>')
def unfinalize_criteria(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("UPDATE events SET criteria_finalized = FALSE WHERE id = %s", (event_id,))
    conn.commit()
    conn.close()
    flash('Criteria unfinalized successfully.')
    return redirect(url_for('edit_event', event_id=event_id))



@app.route('/finalize_event/<int:event_id>')
def finalize_event(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("UPDATE events SET finalized = TRUE WHERE id = %s", (event_id,))
    conn.commit()
    conn.close()
    flash('Event finalized successfully. No further edits are allowed.')
    return redirect(url_for('edit_event', event_id=event_id))

@app.route('/unfinalize_event/<int:event_id>')
def unfinalize_event(event_id):
    user = get_current_user()
    if not user or user['role'] != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("UPDATE events SET finalized = FALSE WHERE id = %s", (event_id,))
    conn.commit()
    conn.close()
    flash('Event unfinalized successfully. Edits are now allowed.')
    return redirect(url_for('edit_event', event_id=event_id))

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )


