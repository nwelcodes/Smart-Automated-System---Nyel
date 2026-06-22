import mysql.connector

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='',
        database='tabulation_sql'
    )

def update_criteria_categories():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if 'category' column exists, if not, add it
    cursor.execute("SHOW COLUMNS FROM criteria LIKE 'category'")
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE criteria ADD COLUMN category VARCHAR(255)")

    # Sample categories for criteria
    categories = {
        1: 'Technical Skills',
        2: 'Presentation',
        3: 'Creativity',
        4: 'Overall Impact'
    }

    for crit_id, category in categories.items():
        cursor.execute("UPDATE criteria SET category = %s WHERE id = %s", (category, crit_id))

    # Add a new criterion
    cursor.execute("INSERT INTO criteria (name, weight, category) VALUES (%s, %s, %s)", ('Innovation', 0.25, 'Creativity'))

    conn.commit()
    conn.close()
    print("Criteria categories updated and new criterion added!")

if __name__ == '__main__':
    update_criteria_categories()
