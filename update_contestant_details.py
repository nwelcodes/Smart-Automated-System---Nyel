import mysql.connector

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='',
        database='tabulation_sql'
    )

def update_contestant_details():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if 'age' column exists, if not, add it
    cursor.execute("SHOW COLUMNS FROM users LIKE 'age'")
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE users ADD COLUMN age INT")

    # Check if 'motto' column exists, if not, add it
    cursor.execute("SHOW COLUMNS FROM users LIKE 'motto'")
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE users ADD COLUMN motto TEXT")

    # Check if 'picture' column exists, if not, add it
    cursor.execute("SHOW COLUMNS FROM users LIKE 'picture'")
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE users ADD COLUMN picture VARCHAR(255)")

    conn.commit()
    conn.close()
    print("Contestant details columns added!")

if __name__ == '__main__':
    update_contestant_details()
