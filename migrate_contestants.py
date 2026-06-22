import mysql.connector

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='',
        database='tabulation_mysqld'
    )

def migrate_contestants():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Get all contestant users
    cursor.execute("SELECT * FROM users WHERE role = 'contestant'")
    contestants = cursor.fetchall()

    for contestant in contestants:
        # Insert into contestants table
        cursor.execute("""
            INSERT INTO contestants (name, team_name, contestant_number, age, motto, picture)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (contestant['name'], contestant['team_name'], contestant['contestant_number'], contestant['age'], contestant['motto'], contestant['picture']))

        # Get the new contestant_id
        new_contestant_id = cursor.lastrowid

        # Update votes where judge_id or contestant_id matches the old user_id
        # Since contestant_id in votes was previously user_id, update to new_contestant_id
        cursor.execute("UPDATE votes SET contestant_id = %s WHERE contestant_id = %s", (new_contestant_id, contestant['id']))

    # Delete contestant users from users table
    cursor.execute("DELETE FROM users WHERE role = 'contestant'")

    conn.commit()
    conn.close()
    print("Migration completed successfully!")

if __name__ == '__main__':
    migrate_contestants()
