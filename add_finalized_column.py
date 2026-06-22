import mysql.connector

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='',
        database='tabulation_mysqld'
    )

def add_finalized_column():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("ALTER TABLE events ADD COLUMN finalized BOOLEAN DEFAULT FALSE")
        print("Added finalized column to events table.")
    except mysql.connector.Error as err:
        if err.errno == 1060:  # Column already exists
            print("Finalized column already exists.")
        else:
            print(f"Error: {err}")
    finally:
        conn.commit()
        conn.close()

if __name__ == '__main__':
    add_finalized_column()
