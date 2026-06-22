import mysql.connector
import bcrypt

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='',
        database='tabulation_mysqld'
    )

# Hash password
def hash_password(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

# Populate script
def populate_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Insert sample contestants
    contestants = [
        ('Black Contestant', 'Team A', '001', 25, 'Code with Passion', '076d98265d5d25371521c16e92577b00.jpg'),
        ('White Contestant', 'Team B', '002', 26, 'Innovate and Inspire', None)
    ]
    cursor.executemany("INSERT IGNORE INTO contestants (name, team_name, contestant_number, age, motto, picture) VALUES (%s, %s, %s, %s, %s, %s)", contestants)

    # Get IDs for votes
    cursor.execute("SELECT id FROM users WHERE role = 'judge'")
    judge_ids = [row[0] for row in cursor.fetchall()]
    cursor.execute("SELECT id FROM contestants")
    contestant_ids = [row[0] for row in cursor.fetchall()]
    cursor.execute("SELECT id FROM criteria")
    criterion_ids = [row[0] for row in cursor.fetchall()]

    # Insert sample events
    events = [
        ('Mr AISAT', 'Annual Mr AISAT competition', 'active'),
        ('Methology', 'Methology event description', 'inactive')
    ]
    cursor.executemany("INSERT IGNORE INTO events (title, description, status) VALUES (%s, %s, %s)", events)

    # Set current event to the first one
    cursor.execute("UPDATE settings SET current_event_id = (SELECT id FROM events WHERE title = 'Mr AISAT' LIMIT 1) WHERE id = 1")

    # Sample votes (judge 1 voting on contestant 1, etc.)
    votes = []
    for judge_id in judge_ids:
        for contestant_id in contestant_ids:
            for criterion_id in criterion_ids:
                score = 8.5  # Sample score; randomize if needed
                votes.append((judge_id, contestant_id, criterion_id, score))
    cursor.executemany("INSERT IGNORE INTO votes (judge_id, contestant_id, criterion_id, score) VALUES (%s, %s, %s, %s)", votes)

    conn.commit()
    conn.close()
    print("Database populated with sample data!")

if __name__ == '__main__':
    populate_db()